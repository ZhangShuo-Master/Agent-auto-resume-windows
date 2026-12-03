"""Synthetic Antigravity home, protobuf builders, and loopback Connect RPC test double."""
from __future__ import annotations

from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import sqlite3
import threading
import time
import uuid

from codex_auto_resume.antigravity import protobuf_lite as pb

BASE = 1788628000.0
RESET = BASE + 3600.0


def _encode_varint(value: int) -> bytes:
    out = bytearray()
    v = int(value)
    while True:
        b = v & 0x7F
        v >>= 7
        if v:
            out.append(b | 0x80)
        else:
            out.append(b)
            return bytes(out)


def _tag(field_num: int, wire_type: int) -> bytes:
    return _encode_varint((field_num << 3) | wire_type)


def _f_varint(field_num: int, value: int) -> bytes:
    return _tag(field_num, 0) + _encode_varint(value)


def _f_bytes(field_num: int, data: bytes) -> bytes:
    return _tag(field_num, 2) + _encode_varint(len(data)) + data


def encode_timestamp(ts: float | None) -> bytes:
    if ts is None:
        return b""
    sec = int(ts)
    nanos = int(round((float(ts) - sec) * 1_000_000_000))
    if nanos < 0:
        nanos = 0
    return _f_varint(1, sec) + (_f_varint(2, nanos) if nanos else b"")


def encode_metadata(*, created_at: float | None = None, started_at: float | None = None,
                    completed_at: float | None = None, source: int | None = None,
                    execution_id: str | None = None, total_tokens: int | None = None,
                    model_num: int | None = None) -> bytes:
    parts = []
    if created_at is not None:
        parts.append(_f_bytes(1, encode_timestamp(created_at)))
    if source is not None:
        parts.append(_f_varint(3, source))
    if completed_at is not None:
        parts.append(_f_bytes(8, encode_timestamp(completed_at)))
    if total_tokens is not None:
        parts.append(_f_bytes(9, _f_varint(1, total_tokens)))
    if model_num is not None:
        parts.append(_f_varint(11, model_num))
    if execution_id is not None:
        parts.append(_f_bytes(12, execution_id.encode("utf-8")))
    if started_at is not None:
        parts.append(_f_bytes(32, encode_timestamp(started_at)))
    return b"".join(parts)


def encode_error_details(*, user_error: str = "", short_error: str = "", full_error: str = "",
                         is_benign: bool = False, error_code: int | None = None,
                         model_error: str = "", rpc_error_details: tuple[str, ...] = ()) -> bytes:
    parts = []
    if user_error:
        parts.append(_f_bytes(1, user_error.encode("utf-8")))
    if short_error:
        parts.append(_f_bytes(2, short_error.encode("utf-8")))
    if full_error:
        parts.append(_f_bytes(3, full_error.encode("utf-8")))
    if is_benign:
        parts.append(_f_varint(4, 1))
    if error_code is not None:
        parts.append(_f_varint(7, error_code))
    if model_error:
        parts.append(_f_bytes(9, model_error.encode("utf-8")))
    for detail in rpc_error_details:
        parts.append(_f_bytes(10, detail.encode("utf-8")))
    return b"".join(parts)


def encode_user_input_payload(text: str, *, step_status: int = pb.STEP_STATUS_DONE,
                              meta_blob: bytes = b"", client_id: str | None = None,
                              queued: bool = False) -> bytes:
    item = _f_bytes(1, text.encode("utf-8"))
    ui_parts = [_f_bytes(3, item)]
    if queued:
        ui_parts.append(_f_varint(6, 1))
    if client_id:
        ui_parts.append(_f_bytes(19, client_id.encode("utf-8")))
    ui_blob = b"".join(ui_parts)
    step_parts = [_f_varint(1, pb.STEP_TYPE_USER_INPUT), _f_varint(4, step_status)]
    if meta_blob:
        step_parts.append(_f_bytes(5, meta_blob))
    step_parts.append(_f_bytes(19, ui_blob))
    return b"".join(step_parts)


def encode_error_message_payload(err_blob: bytes, *, step_type: int = pb.STEP_TYPE_ERROR_MESSAGE,
                                 step_status: int = pb.STEP_STATUS_DONE, meta_blob: bytes = b"") -> bytes:
    step_parts = [_f_varint(1, step_type), _f_varint(4, step_status)]
    if meta_blob:
        step_parts.append(_f_bytes(5, meta_blob))
    if step_type == pb.STEP_TYPE_ERROR_MESSAGE and err_blob:
        step_parts.append(_f_bytes(24, _f_bytes(3, err_blob) + _f_varint(5, 1)))
    return b"".join(step_parts)


def quota_error_info(reset_ts: float | None = RESET, *, delay: str | None = None,
                     model: str = "gemini-4-hydrogen-high") -> list[str]:
    meta: dict[str, str] = {"model": model, "uiMessage": "true"}
    if reset_ts is not None:
        meta["quotaResetTimeStamp"] = datetime.fromtimestamp(reset_ts, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    if delay is not None:
        meta["quotaResetDelay"] = delay
    err_info = {
        "@type": "type.googleapis.com/google.rpc.ErrorInfo",
        "reason": "QUOTA_EXHAUSTED",
        "domain": "cloudcode-pa.googleapis.com",
        "metadata": meta,
    }
    entries = [json.dumps(err_info)]
    if delay is not None:
        entries.append(json.dumps({"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": delay}))
    return entries


class AntigravityHome:
    """Synthetic Antigravity home on disk for hermetic unit and E2E tests."""

    def __init__(self, root: Path, *, kind: str = "desktop"):
        self.root = Path(root)
        self.kind = kind
        self.root.mkdir(parents=True, exist_ok=True)
        (self.root / "conversations").mkdir(exist_ok=True)
        (self.root / "brain").mkdir(exist_ok=True)
        (self.root / "daemon").mkdir(exist_ok=True)
        (self.root / "presence").mkdir(exist_ok=True)
        with self._db(self.root / "conversation_summaries.db") as db:
            db.execute(
                "CREATE TABLE conversation_summaries ("
                "conversation_id TEXT PRIMARY KEY, title TEXT, preview TEXT, step_count INTEGER, "
                "last_modified_time TEXT, workspace_uris TEXT, status TEXT, source TEXT, project_id TEXT, "
                "parent_conversation_id TEXT, nesting_depth INTEGER, not_fully_idle INTEGER, killed INTEGER)"
            )

    @staticmethod
    def _db(path: Path):
        conn = sqlite3.connect(path)

        class _Scope:
            def __enter__(self):
                return conn

            def __exit__(self, exc_type, *_):
                if exc_type is None:
                    conn.commit()
                conn.close()

        return _Scope()

    def _ensure_conv_db(self, thread_id: str) -> Path:
        db_path = self.root / "conversations" / f"{thread_id}.db"
        if not db_path.is_file():
            with self._db(db_path) as db:
                db.execute(
                    "CREATE TABLE steps (idx INTEGER PRIMARY KEY, step_type INTEGER, status INTEGER, "
                    "has_subtrajectory INTEGER, metadata BLOB, error_details BLOB, permissions BLOB, "
                    "task_details BLOB, render_info BLOB, step_payload BLOB, step_format INTEGER)"
                )
        return db_path

    def add_conversation(self, thread_id: str, *, workspace_uri: str = "file:///d%3A/Work/Demo",
                         project_id: str | None = None, title: str = "User prompt secret title",
                         preview: str = "Private user preview text", status: str = "CASCADE_RUN_STATUS_IDLE",
                         source: str = "", parent_id: str = "", nesting_depth: int = 0,
                         not_fully_idle: int = 0, killed: int = 0) -> None:
        self._ensure_conv_db(thread_id)
        with self._db(self.root / "conversation_summaries.db") as db:
            db.execute(
                "INSERT OR REPLACE INTO conversation_summaries VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (thread_id, title, preview, 0, "2026-12-03 10:00:00Z",
                 json.dumps([workspace_uri]) if workspace_uri else "[]",
                 status, source, project_id, parent_id, nesting_depth, not_fully_idle, killed),
            )

    def add_user_step(self, thread_id: str, idx: int, text: str, *, status: int = pb.STEP_STATUS_DONE,
                      created_at: float = BASE, execution_id: str | None = None,
                      client_id: str | None = None, queued: bool = False) -> None:
        db_path = self._ensure_conv_db(thread_id)
        meta = encode_metadata(created_at=created_at, started_at=created_at,
                               completed_at=None if status in pb.IN_PROGRESS_STEP_STATUSES else created_at,
                               source=pb.SOURCE_USER_EXPLICIT, execution_id=execution_id)
        payload = encode_user_input_payload(text, step_status=status, meta_blob=meta,
                                            client_id=client_id, queued=queued)
        with self._db(db_path) as db:
            db.execute(
                "INSERT OR REPLACE INTO steps VALUES (?,?,?,?,?,NULL,NULL,NULL,NULL,?,0)",
                (idx, pb.STEP_TYPE_USER_INPUT, status, 0, meta, payload),
            )

    def add_progress_step(self, thread_id: str, idx: int, *, step_type: int = pb.STEP_TYPE_PLANNER_RESPONSE,
                          status: int = pb.STEP_STATUS_DONE, created_at: float = BASE + 1,
                          execution_id: str | None = None, tokens: int | None = None,
                          model_num: int | None = None) -> None:
        db_path = self._ensure_conv_db(thread_id)
        meta = encode_metadata(created_at=created_at, started_at=created_at,
                               completed_at=None if status in pb.IN_PROGRESS_STEP_STATUSES else created_at + 1,
                               source=pb.SOURCE_MODEL, execution_id=execution_id,
                               total_tokens=tokens, model_num=model_num)
        with self._db(db_path) as db:
            db.execute(
                "INSERT OR REPLACE INTO steps VALUES (?,?,?,?,?,NULL,NULL,NULL,NULL,?,0)",
                (idx, step_type, status, 0, meta, _f_varint(1, step_type) + _f_varint(4, status)),
            )

    def add_error_step(self, thread_id: str, idx: int, *, step_type: int = pb.STEP_TYPE_ERROR_MESSAGE,
                       status: int = pb.STEP_STATUS_DONE, error_code: int | None = 429,
                       short_error: str = "RESOURCE_EXHAUSTED", user_error: str = "Quota exhausted",
                       rpc_error_details: tuple[str, ...] = (), is_benign: bool = False,
                       created_at: float = BASE + 2, execution_id: str | None = None,
                       in_column: bool = True, in_payload: bool = True) -> None:
        db_path = self._ensure_conv_db(thread_id)
        meta = encode_metadata(created_at=created_at, started_at=created_at, completed_at=created_at,
                               source=pb.SOURCE_SYSTEM, execution_id=execution_id)
        err = encode_error_details(user_error=user_error, short_error=short_error, is_benign=is_benign,
                                   error_code=error_code, rpc_error_details=rpc_error_details)
        payload = encode_error_message_payload(err if in_payload else b"", step_type=step_type,
                                               step_status=status, meta_blob=meta)
        with self._db(db_path) as db:
            db.execute(
                "INSERT OR REPLACE INTO steps VALUES (?,?,?,?,?,?,NULL,NULL,NULL,?,0)",
                (idx, step_type, status, 0, meta, err if in_column else None, payload),
            )

    def remove_step(self, thread_id: str, idx: int) -> None:
        db_path = self._ensure_conv_db(thread_id)
        with self._db(db_path) as db:
            db.execute("DELETE FROM steps WHERE idx=?", (idx,))

    def write_transcript(self, thread_id: str, entries: list[dict], *,
                         trailing_newline: bool = True, raw_tail: str = "") -> Path:
        path = self.root / "brain" / thread_id / ".system_generated" / "logs" / "transcript.jsonl"
        path.parent.mkdir(parents=True, exist_ok=True)
        body = "\n".join(json.dumps(e) for e in entries)
        if entries and trailing_newline:
            body += "\n"
        body += raw_tail
        path.write_text(body, encoding="utf-8")
        return path

    def write_hub(self, port: int, pid: int, *, csrf_token: str = "csrf-tok",
                  filename: str | None = None) -> Path:
        name = filename or f"hub_{port}.json"
        path = self.root / "daemon" / name
        path.write_text(json.dumps({"pid": pid, "httpPort": port, "csrfToken": csrf_token}), encoding="utf-8")
        return path

    def write_presence_lock(self, thread_id: str, pid: int | None, *, created: int | None = None,
                            raw_text: str | None = None) -> Path:
        path = self.root / "presence" / f"{thread_id}.lock"
        if raw_text is not None:
            path.write_text(raw_text, encoding="utf-8")
            return path
        payload = {"pid": pid}
        if created is not None:
            payload["created"] = created
        path.write_text(json.dumps(payload), encoding="utf-8")
        return path


class FakeLanguageServer:
    """Real loopback HTTP/1.1 Connect RPC test double bound on 127.0.0.1."""

    def __init__(self, *, csrf_token: str = "csrf-tok"):
        self.csrf_token = csrf_token
        self.trajectories: dict[str, dict] = {}
        self.quota_payload: dict = {
            "groups": [
                {
                    "label": "Gemini Models",
                    "windows": [
                        {"bucketId": "gemini-5h", "window": "5h", "remainingFraction": 0.9, "resetTime": "2026-12-03T18:00:00Z"},
                        {"bucketId": "gemini-weekly", "window": "weekly", "remainingFraction": 0.8, "resetTime": "2026-12-10T00:00:00Z"},
                    ],
                },
                {
                    "label": "Claude and GPT models",
                    "windows": [
                        {"bucketId": "3p-5h", "window": "5h", "remainingFraction": 0.75, "resetTime": "2026-12-03T18:00:00Z"},
                        {"bucketId": "3p-weekly", "window": "weekly", "remainingFraction": 0.6, "resetTime": "2026-12-10T00:00:00Z"},
                    ],
                },
            ]
        }
        self.calls: list[tuple[str, dict, dict]] = []
        self.send_handler = None
        self.delete_handler = None
        self._server = None
        self._thread = None

    @property
    def port(self) -> int:
        return self._server.server_address[1]

    def __enter__(self):
        parent = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, format, *args):
                return

            def do_POST(self):
                length = int(self.headers.get("Content-Length") or 0)
                raw = self.rfile.read(length) if length > 0 else b"{}"
                payload = json.loads(raw.decode("utf-8")) if raw else {}
                headers = {k.lower(): v for k, v in self.headers.items()}
                parent.calls.append((self.path, payload, headers))
                if headers.get("x-codeium-csrf-token") != parent.csrf_token:
                    body = json.dumps({"code": "unauthenticated"}).encode("utf-8")
                    self.send_response(401)
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                    return

                status = 200
                resp: dict = {}
                if self.path.endswith("/GetStatus"):
                    resp = {"status": "ok"}
                elif self.path.endswith("/RetrieveUserQuotaSummary"):
                    resp = parent.quota_payload
                elif self.path.endswith("/GetAllCascadeTrajectories"):
                    resp = {"trajectorySummaries": dict(parent.trajectories)}
                elif self.path.endswith("/SendUserCascadeMessage"):
                    if parent.send_handler is not None:
                        outcome = parent.send_handler(payload, self)
                        if outcome is None:
                            return
                        status, resp = outcome
                    else:
                        resp = {"cascadeId": payload.get("cascadeId"), "executionStatus": "EXECUTION_STATUS_RUNNING"}
                elif self.path.endswith("/DeleteQueuedUserInputStep"):
                    if parent.delete_handler is not None:
                        status, resp = parent.delete_handler(payload)
                    else:
                        resp = {"success": True}
                else:
                    status = 404
                    resp = {"code": "not_found"}

                body = json.dumps(resp).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()
        return self

    def __exit__(self, *_):
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()
