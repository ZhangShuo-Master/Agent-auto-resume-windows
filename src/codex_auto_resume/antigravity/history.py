"""Read-only Antigravity history & queue SQLite + transcript source."""
from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path, PureWindowsPath
import sqlite3
import time

from .. import antigravity_homes, failures as core_failures, guards, homes as homes_module, projects
from ..domain import ids, skips
from ..domain.errors import HistoryNotYet, SourceError
from .paths import discover_homes, home_kind
from .protobuf_lite import (
    STEP_STATUS_ERROR,
    STEP_STATUS_QUEUED,
    STEP_TYPE_ERROR_MESSAGE,
    STEP_TYPE_USER_INPUT,
)
from .trajectory import (
    decode_steps_and_turns,
    decode_workspace,
    label_text,
    queue_uuid,
    read_transcript,
    turn_to_raw,
    turn_uuid,
    valid_epoch,
)
from .usage import model_pool_for

_UNKNOWN_RESET = {"reset_at": None, "limit_type": "unknown", "uncertain": True}
_LATER_MESSAGE = "later_message"
_NOTHING_LATER = "nothing_later"
_NO_ANCHOR = "no_anchor"
_UNREADABLE = "unreadable"


class LocalSource:
    """Read-only inspector over one Antigravity home directory."""

    def __init__(self, home: str | Path, *, chains=None, kind: str | None = None):
        self.home = Path(home)
        self.chains = chains
        self.kind = kind or ("cli" if "cli" in self.home.name.lower() else "desktop")
        self._extra_homes: dict[str, tuple[str, object]] = {}
        self._failure_scan_cache: dict[str, tuple[tuple, bool]] = {}

    def attach_extra_homes(self, mapping: dict[str, tuple[str, object]]) -> None:
        self._extra_homes = dict(mapping)

    def extra_home(self, home_key: str):
        return self._extra_homes.get(home_key)

    @contextmanager
    def _ro_db(self, path: Path):
        if not path.is_file():
            raise SourceError("database_missing")
        uri = path.resolve().as_uri() + "?mode=ro"
        try:
            conn = sqlite3.connect(uri, uri=True, timeout=1.0)
            conn.row_factory = sqlite3.Row
        except sqlite3.Error:
            raise SourceError("database_unreadable") from None
        try:
            yield conn
        except sqlite3.Error:
            raise SourceError("database_query_failed") from None
        finally:
            conn.close()

    def _summaries_path(self) -> Path:
        return self.home / "conversation_summaries.db"

    def _conv_path(self, thread_id: str) -> Path:
        if not ids.is_uuid(thread_id):
            raise SourceError("invalid_thread_id")
        return self.home / "conversations" / f"{thread_id}.db"

    def _transcript_path(self, thread_id: str) -> Path:
        return self.home / "brain" / thread_id / ".system_generated" / "logs" / "transcript.jsonl"

    def _read_summaries(self) -> dict[str, dict]:
        path = self._summaries_path()
        convs_dir = self.home / "conversations"
        if not path.is_file():
            has_dbs = False
            try:
                has_dbs = convs_dir.is_dir() and any(convs_dir.glob("*.db"))
            except OSError:
                has_dbs = False
            if not has_dbs:
                raise HistoryNotYet("history_not_created")
            raise SourceError("summaries_missing")
        with self._ro_db(path) as conn:
            cols = {row[1] for row in conn.execute("PRAGMA table_info(conversation_summaries)")}
            if "conversation_id" not in cols:
                raise SourceError("summaries_schema_unexpected")
            wanted = [c for c in ("conversation_id", "workspace_uris", "status", "source", "project_id",
                                   "parent_conversation_id", "nesting_depth", "killed", "not_fully_idle")
                      if c in cols]
            rows = conn.execute(f"SELECT {','.join(wanted)} FROM conversation_summaries").fetchall()
        found: dict[str, dict] = {}
        for row in rows:
            tid = row["conversation_id"]
            if not ids.is_uuid(tid):
                continue
            found[tid] = {key: row[key] for key in row.keys()}
        return found

    @staticmethod
    def _is_user_owned(summary: dict | None) -> bool:
        if not isinstance(summary, dict) or summary.get("nesting_depth") not in (None, 0):
            return False
        parent = summary.get("parent_conversation_id")
        if isinstance(parent, str) and parent.strip():
            return False
        return summary.get("killed") in (None, 0, False)

    def _load_steps_and_turns(self, thread_id: str, markers=()):
        """Load committed turns and queued steps for ``thread_id``."""
        conv_path = self._conv_path(thread_id)
        with self._ro_db(conv_path) as conn:
            cols = {row[1] for row in conn.execute("PRAGMA table_info(steps)")}
            if not {"idx", "step_type", "status"} <= cols:
                raise SourceError("steps_schema_unexpected")
            wanted = [c for c in ("idx", "step_type", "status", "metadata", "error_details", "step_payload")
                      if c in cols]
            rows = conn.execute(f"SELECT {','.join(wanted)} FROM steps ORDER BY idx ASC").fetchall()
        tmap, tmeta = read_transcript(self._transcript_path(thread_id))
        return decode_steps_and_turns(thread_id, rows, tmap, tmeta, markers=markers)

    # -------------------------------------------------------------- detection
    def latest(self, thread_id: str) -> dict | None:
        if not ids.is_uuid(thread_id):
            return None
        try:
            summaries = self._read_summaries()
            if thread_id not in summaries or not self._is_user_owned(summaries[thread_id]):
                return None
            turns, _q, _m, _max_idx, _tmeta = self._load_steps_and_turns(thread_id)
        except (SourceError, sqlite3.Error, OSError, ValueError):
            return None
        return turn_to_raw(thread_id, turns[-1]) if turns else None

    @staticmethod
    def _db_wal_stamp(conv_path: Path) -> tuple:
        st = conv_path.stat()
        wal = conv_path.parent / f"{conv_path.name}-wal"
        try:
            wst = wal.stat()
            wal_stamp = (wst.st_mtime_ns, wst.st_size)
        except OSError:
            wal_stamp = (0, 0)
        return (st.st_mtime_ns, st.st_size, *wal_stamp)

    def _last_turn_may_be_failed(self, tid: str, conv_path: Path) -> bool:
        """Fast SQLite+WAL pre-filter skipping healthy conversations before full decoding."""
        try:
            stamp = self._db_wal_stamp(conv_path)
        except OSError:
            return True
        cached = self._failure_scan_cache.get(tid)
        if cached is not None and cached[0] == stamp:
            return cached[1]
        with self._ro_db(conv_path) as conn:
            cols = {row[1] for row in conn.execute("PRAGMA table_info(steps)")}
            if not {"idx", "step_type", "status"} <= cols:
                raise SourceError("steps_schema_unexpected")
            cond = "step_type = ? OR status = ?"
            params: list = [STEP_TYPE_ERROR_MESSAGE, STEP_STATUS_ERROR]
            if "error_details" in cols:
                cond += " OR (error_details IS NOT NULL AND length(error_details) > 0)"
            row = conn.execute(
                f"SELECT 1 FROM steps WHERE idx >= COALESCE(("
                f"SELECT MAX(idx) FROM steps WHERE step_type = ? AND status != ?"
                f"), 0) AND ({cond}) LIMIT 1",
                (STEP_TYPE_USER_INPUT, STEP_STATUS_QUEUED, *params),
            ).fetchone()
            may_fail = row is not None
        if len(self._failure_scan_cache) >= 2048:
            self._failure_scan_cache.clear()
        self._failure_scan_cache[tid] = (stamp, may_fail)
        return may_fail

    def latest_failures(self, since: float, *, needs_you=frozenset(), admissible: bool = False,
                        shapes: bool = False) -> list[dict]:
        if type(since) not in (int, float) or not (since >= 0):
            raise SourceError("invalid_since")
        summaries = self._read_summaries()
        found: list[dict] = []
        for tid, summary in summaries.items():
            if not self._is_user_owned(summary):
                continue
            conv_path = self.home / "conversations" / f"{tid}.db"
            if not conv_path.is_file():
                continue
            try:
                if not self._last_turn_may_be_failed(tid, conv_path):
                    continue
                turns, _q, _m, _max_idx, _tmeta = self._load_steps_and_turns(tid)
            except (SourceError, sqlite3.Error, OSError, ValueError):
                continue
            if not turns or turns[-1]["status"] != "failed":
                continue
            last = turns[-1]
            completed = last["completed_at"]
            if valid_epoch(completed) is None or completed < since:
                continue
            raw = turn_to_raw(tid, last)
            err_cls = last.get("error_classification") or {}
            cat = err_cls.get("category") or core_failures.UNKNOWN
            if shapes:
                raw["shape"] = {
                    "code": cat,
                    "status": (last.get("error_step") or ({}, None))[0].get("error_code"),
                    "form": "tagged",
                    "has_message": False,
                }
            if admissible:
                raw["admissible"] = cat in core_failures.ADMISSIBLE
            found.append(raw)
        found.sort(key=lambda item: item.get("completed_at") or 0.0, reverse=True)
        return found

    def passed_over(self, since: float, before: float, *, every_status: bool = False,
                    known=frozenset(), newest=None, deadline=None) -> dict:
        if type(since) not in (int, float) or type(before) not in (int, float):
            raise SourceError("invalid_window")
        summaries = self._read_summaries()
        passed, seen, more, unchecked, checked = [], 0, 0, 0, 0
        items = list(summaries.items())
        for index, (tid, summary) in enumerate(items):
            if deadline is not None and time.monotonic() > deadline:
                unchecked = len(items) - index
                break
            if newest is not None and checked >= newest:
                more = len(items) - index
                break
            conv_path = self.home / "conversations" / f"{tid}.db"
            if not conv_path.is_file():
                continue
            checked += 1
            try:
                turns, _q, _m, _max_idx, _tmeta = self._load_steps_and_turns(tid)
            except (SourceError, sqlite3.Error, OSError, ValueError):
                continue
            if not turns:
                continue
            last = turns[-1]
            failed = last["status"] == "failed"
            completed = last["completed_at"]
            inside = valid_epoch(completed) is not None and completed >= since
            if failed and inside:
                seen += 1
            if last["turn_id"] in known:
                continue
            if not self._is_user_owned(summary):
                if failed:
                    passed.append({
                        "thread_id": tid, "turn_id": last["turn_id"], "turns_id": None,
                        "status": "failed", "category": None, "completed_at": completed,
                        "reason": skips.OTHER_KIND, "kind": "subagent",
                    })
                continue
            if failed and not inside and valid_epoch(completed) is not None and completed >= before:
                err_cls = last.get("error_classification") or {}
                cat = err_cls.get("category") or core_failures.UNKNOWN
                passed.append({
                    "thread_id": tid, "turn_id": last["turn_id"], "turns_id": None,
                    "status": "failed", "category": cat, "completed_at": completed,
                    "reason": skips.BEFORE_WINDOW, "kind": skips.kind(cat),
                })
            elif every_status and not failed:
                passed.append({
                    "thread_id": tid, "turn_id": last["turn_id"], "turns_id": None,
                    "status": last["status"], "category": None, "completed_at": completed,
                    "reason": None, "kind": None,
                })
        return {"seen": seen, "passed": passed, "more": more, "unchecked": unchecked}

    def stalled_turns(self, since: float, quiet_seconds: float, now: float) -> list[dict]:
        if valid_epoch(since) is None or type(quiet_seconds) is not int or quiet_seconds <= 0:
            raise SourceError("invalid_stall_window")
        summaries = self._read_summaries()
        found = []
        for tid, summary in summaries.items():
            if not self._is_user_owned(summary) or not (self.home / "conversations" / f"{tid}.db").is_file():
                continue
            try:
                turns, _q, _m, _max_idx, _tmeta = self._load_steps_and_turns(tid)
            except (SourceError, sqlite3.Error, OSError, ValueError):
                continue
            if not turns or turns[-1]["status"] != "inProgress":
                continue
            last = turns[-1]
            started, moved = last["started_at"], last["last_ts"] or last["started_at"]
            if started is not None and moved is not None and since <= started <= now - quiet_seconds and now - moved >= quiet_seconds:
                found.append({"thread_id": tid, "turn_id": last["turn_id"], "moved_at": moved})
        return found

    # -------------------------------------------------------------- identity & guards
    def identity(self, thread_id: str) -> dict:
        blank = {"name": None, "project": None, "cwd_basename": None}
        if not ids.is_uuid(thread_id):
            return blank
        try:
            row = self._read_summaries().get(thread_id)
        except (SourceError, sqlite3.Error, OSError, ValueError):
            return blank
        if row is None:
            return blank
        ws = decode_workspace(row.get("workspace_uris"))
        base = label_text(PureWindowsPath(ws[4:] if ws.startswith("\\\\?\\") else ws).name) if ws else None
        proj = label_text(row.get("project_id")) if isinstance(row.get("project_id"), str) else None
        return {"name": None, "project": proj or base, "cwd_basename": base}

    def project_key(self, thread_id: str):
        if not ids.is_uuid(thread_id):
            return None
        try:
            row = self._read_summaries().get(thread_id)
        except (SourceError, sqlite3.Error, OSError, ValueError):
            return None
        if row is None:
            return None
        return projects.key_for(row.get("project_id"), decode_workspace(row.get("workspace_uris")))

    def task_facts(self, thread_id: str, *, fingerprint: bool = False, tokens: bool = False) -> dict:
        found = {"print": None, "tokens": None}
        if not ids.is_uuid(thread_id) or not (fingerprint or tokens):
            return found
        try:
            row = self._read_summaries().get(thread_id)
            turns, _q, _m, _max_idx, _tmeta = self._load_steps_and_turns(thread_id)
        except (SourceError, sqlite3.Error, OSError, ValueError):
            return found
        if not turns:
            return found
        last = turns[-1]
        if tokens and last.get("tokens") is not None:
            found["tokens"] = guards.tokens(last["tokens"])
        if fingerprint:
            ws = decode_workspace((row or {}).get("workspace_uris"))
            err_cls = last.get("error_classification") or {}
            model = err_cls.get("model") or (str(last["model_num"]) if last.get("model_num") is not None else None)
            found["print"] = guards.fingerprint(model, self.kind, ws or "none")
        return found

    def progress(self, thread_id: str, after_ordinal: int) -> dict:
        empty = {"later_turn": False, "later_completed": False, "assistant_reply": False}
        if not ids.is_uuid(thread_id) or type(after_ordinal) is not int:
            return empty
        try:
            turns, _q, _m, _max_idx, _tmeta = self._load_steps_and_turns(thread_id)
        except (SourceError, sqlite3.Error, OSError, ValueError):
            return empty
        later = [t for t in turns if t["ordinal"] > after_ordinal]
        return {
            "later_turn": bool(later),
            "later_completed": any(t["status"] == "completed" and t["completed_at"] is not None for t in later),
            "assistant_reply": any(t["status"] == "completed" and t["has_progress"] for t in later),
        }

    def reset_hint(self, thread_id: str, turn_id: str) -> dict:
        if not ids.is_uuid(thread_id) or not ids.is_uuid(turn_id):
            return dict(_UNKNOWN_RESET)
        try:
            turns, _q, _m, _max_idx, _tmeta = self._load_steps_and_turns(thread_id)
        except (SourceError, sqlite3.Error, OSError, ValueError):
            return dict(_UNKNOWN_RESET)
        for turn in turns:
            if turn["turn_id"] == turn_id and turn["status"] == "failed":
                err_cls = turn.get("error_classification") or {}
                if err_cls.get("category") != core_failures.USAGE_LIMIT:
                    return dict(_UNKNOWN_RESET)
                reset_at = err_cls.get("reset_at")
                return {
                    "reset_at": float(reset_at) if valid_epoch(reset_at) is not None else None,
                    "limit_type": "quota_exhausted" if reset_at is not None else "unknown",
                    "uncertain": reset_at is None,
                }
        return dict(_UNKNOWN_RESET)

    # -------------------------------------------------------------- delivery reconciliation
    @staticmethod
    def _identity(thread_id, marker):
        if not ids.is_uuid(thread_id) or not ids.is_delivery_proof(marker) or marker == thread_id:
            raise SourceError("invalid_delivery_identity")

    def marker_rows(self, thread_id: str, marker: str) -> list:
        self._identity(thread_id, marker)
        _turns, _q, hits, _max_idx, _tmeta = self._load_steps_and_turns(thread_id, markers=(marker,))
        return [{
            "turn_id": hit["turn"]["turn_id"],
            "ordinal": hit["turn"]["ordinal"],
            "status": hit["turn"]["status"],
            "first_unset": hit["first_unset"],
            "starts_turn": hit["starts_turn"],
            "client_id": hit["client_id"],
        } for hit in hits]

    def queued_rows(self, thread_id: str, marker: str) -> list:
        self._identity(thread_id, marker)
        _t, queued, _h, _m, _tm = self._load_steps_and_turns(thread_id, markers=(marker,))
        return [{"id": q["queue_id"], "client_id": q["client_id"]}
                for q in queued if marker in q["matched"]]

    def queued_step_index(self, thread_id: str, queue_id: str, *, require_our_marker: bool = True) -> int | None:
        if not ids.is_uuid(thread_id) or not ids.is_uuid(queue_id):
            return None
        try:
            markers = (ids.MARKER_PREFIX,) if require_our_marker else ()
            _t, queued, _h, _m, _tm = self._load_steps_and_turns(thread_id, markers=markers)
        except (SourceError, sqlite3.Error, OSError, ValueError):
            return None
        for q in queued:
            if q["queue_id"] == queue_id:
                if require_our_marker and ids.MARKER_PREFIX not in q["matched"]:
                    return None
                return q["idx"]
        return None

    def has_any_our_queued(self, thread_id: str) -> bool:
        try:
            _t, queued, _h, _m, _tm = self._load_steps_and_turns(thread_id, markers=(ids.MARKER_PREFIX,))
        except (SourceError, sqlite3.Error, OSError, ValueError):
            return False
        return any(bool(q["matched"]) for q in queued)

    def queue_row(self, thread_id: str, queue_id: str, marker: str) -> dict:
        self._identity(thread_id, marker)
        if not ids.is_uuid(queue_id):
            raise SourceError("invalid_queue_identity")
        _t, queued, _h, _m, _tm = self._load_steps_and_turns(thread_id, markers=(marker,))
        for q in queued:
            if q["queue_id"] == queue_id:
                return {"exists": True, "has_marker": marker in q["matched"]}
        return {"exists": False, "has_marker": False}

    def foreign_queued(self, thread_id: str, marker: str) -> int:
        self._identity(thread_id, marker)
        _t, queued, _h, _m, _tm = self._load_steps_and_turns(thread_id, markers=(marker,))
        return sum(1 for q in queued if marker not in q["matched"])

    def later_turns(self, thread_id: str, after_ordinal: int, marker: str) -> list:
        self._identity(thread_id, marker)
        if type(after_ordinal) is not int:
            raise SourceError("invalid_ordinal")
        turns, _q, _h, _m, _tm = self._load_steps_and_turns(thread_id, markers=(marker,))
        out = []
        for t in turns:
            if t["ordinal"] <= after_ordinal:
                continue
            kind = ("ours" if t["first_is_ours"]
                    else "foreign" if (t["has_first_user_text"] or t["status"] != "inProgress")
                    else "undetermined")
            out.append({"turn_id": t["turn_id"], "ordinal": t["ordinal"], "status": t["status"], "kind": kind})
        return out

    def turn_observation(self, thread_id: str, turn_id: str, marker: str) -> dict:
        self._identity(thread_id, marker)
        if not ids.is_uuid(turn_id):
            raise SourceError("invalid_turn_identity")
        turns, _q, _h, _m, _tm = self._load_steps_and_turns(thread_id, markers=(marker,))
        for index, t in enumerate(turns):
            if t["turn_id"] != turn_id:
                continue
            later = turns[index + 1:]
            return {
                "found": True,
                "ordinal": t["ordinal"],
                "status": t["status"],
                "completed_at": t["completed_at"],
                "progress": t["has_progress"],
                "foreign_user_messages": t["foreign_user_count"],
                "branded_user_messages": t["branded_user_count"],
                "progress_before_foreign": bool(t["foreign_user_count"] and t["progress_before_foreign"]),
                "later_terminal": any(x["status"] in ("completed", "failed", "interrupted") for x in later),
                "later_started": bool(later),
                "compaction_only": False,
            }
        return {"found": False}

    def turn_progress(self, thread_id: str, turn_id: str):
        if not ids.is_uuid(thread_id) or not ids.is_uuid(turn_id):
            return None
        try:
            turns, _q, _h, _m, _tm = self._load_steps_and_turns(thread_id)
        except (SourceError, sqlite3.Error, OSError, ValueError):
            return None
        for t in turns:
            if t["turn_id"] == turn_id:
                return bool(t["has_progress"])
        return False

    def turn_item_counts(self, thread_id: str, turn_id: str):
        if not ids.is_uuid(thread_id) or not ids.is_uuid(turn_id):
            return None
        try:
            turns, _q, _h, _m, _tm = self._load_steps_and_turns(thread_id)
        except (SourceError, sqlite3.Error, OSError, ValueError):
            return None
        for t in turns:
            if t["turn_id"] == turn_id:
                return {"agentMessage": int(t["has_progress"]), "commandExecution": 0, "fileChange": 0,
                        "mcpToolCall": 0, "userMessage": len(t["user_steps"]), "other": 0}
        return None

    def turn_markers(self, thread_id: str, turn_id: str, markers) -> list:
        if not ids.is_uuid(thread_id) or not ids.is_uuid(turn_id):
            raise SourceError("invalid_turn_identity")
        wanted = [m for m in markers if ids.is_delivery_proof(m) and m not in (thread_id, turn_id)]
        if not wanted:
            return []
        _turns, _q, hits, _m, _tm = self._load_steps_and_turns(thread_id, markers=tuple(wanted))
        present: set[str] = set()
        for hit in hits:
            if hit["turn_id"] == turn_id:
                present.update(hit["matched"])
        return [m for m in wanted if m in present]

    def marker_presence(self, thread_id: str, marker: str) -> dict:
        self._identity(thread_id, marker)
        _t, queued, hits, _m, _tm = self._load_steps_and_turns(thread_id, markers=(marker,))
        return {
            "history": len(hits),
            "queue": sum(1 for q in queued if marker in q["matched"]),
        }

    def projection(self, thread_id: str) -> dict:
        if not ids.is_uuid(thread_id):
            return {"table": None, "fresh": None}
        conv_path = self.home / "conversations" / f"{thread_id}.db"
        if not conv_path.is_file():
            return {"table": False, "fresh": None}
        try:
            _turns, _q, _h, max_step_idx, tmeta = self._load_steps_and_turns(thread_id)
        except (SourceError, sqlite3.Error, OSError, ValueError):
            return {"table": None, "fresh": None}
        if tmeta["exists"]:
            if tmeta["fresh"] is None or tmeta["too_large"]:
                return {"table": True, "fresh": None}
            if tmeta["corrupt"] or tmeta["max_step_index"] > max_step_idx:
                return {"table": True, "fresh": False}
        return {"table": True, "fresh": True}

    def activity(self, threads=(), now=None, recent: float = 3600.0, booted=None) -> dict:
        unknown = {"history": None, "running": None, "queued": None}
        if valid_epoch(now) is None or type(recent) not in (int, float) or not recent >= 0:
            return unknown
        try:
            summaries = self._read_summaries()
        except (SourceError, sqlite3.Error, OSError, ValueError):
            return unknown
        wanted = {t for t in threads if ids.is_uuid(t)}
        running, queued_total = 0, 0
        for tid in summaries:
            conv_path = self.home / "conversations" / f"{tid}.db"
            if not conv_path.is_file():
                continue
            try:
                info = conv_path.stat()
            except OSError:
                return unknown
            if tid not in wanted and info.st_mtime < now - recent:
                continue
            proj = self.projection(tid)
            if proj.get("fresh") is False:
                return {"history": False, "running": None, "queued": None}
            if proj.get("fresh") is None:
                return unknown
            try:
                turns, queued, _h, _m, _tm = self._load_steps_and_turns(tid)
            except (SourceError, sqlite3.Error, OSError, ValueError):
                return unknown
            queued_total += len(queued)
            if turns and turns[-1]["status"] == "inProgress":
                running += 1
        return {"history": True, "running": running, "queued": queued_total}

    def taken(self, thread_id: str, kinds, widened=None) -> bool:
        if not ids.is_uuid(thread_id):
            return False
        try:
            summary = self._read_summaries().get(thread_id)
        except (SourceError, sqlite3.Error, OSError, ValueError):
            return False
        return self._is_user_owned(summary) and (self.home / "conversations" / f"{thread_id}.db").is_file()

    def newer_than_engine(self, thread_id: str, kinds, engine_version) -> bool:
        return False

    def rescan_evidence(self, thread_id: str, turn_id: str) -> str:
        if not ids.is_uuid(thread_id) or not ids.is_uuid(turn_id):
            return _UNREADABLE
        try:
            turns, _q, _h, _m, _tm = self._load_steps_and_turns(thread_id, markers=(ids.MARKER_PREFIX,))
        except (SourceError, sqlite3.Error, OSError, ValueError):
            return _UNREADABLE
        for idx, t in enumerate(turns):
            if t["turn_id"] == turn_id:
                for later in turns[idx + 1:]:
                    if later["has_first_user_text"] and not later["first_is_ours"]:
                        return _LATER_MESSAGE
                return _NOTHING_LATER
        return _NO_ANCHOR

    def latest_model_pool(self, thread_id: str) -> str | None:
        if not ids.is_uuid(thread_id):
            return None
        try:
            turns, _q, _h, _m, _tm = self._load_steps_and_turns(thread_id)
        except (SourceError, sqlite3.Error, OSError, ValueError):
            return None
        model = (turns[-1].get("error_classification") or {}).get("model") if turns else None
        return model_pool_for(model) if model else None

    def written(self) -> dict:
        """Last modified timestamps for summaries and newest conversation DBs (diagnostics)."""
        state_ts, hist_ts = None, None
        try:
            s_path = self._summaries_path()
            if s_path.is_file():
                state_ts = float(s_path.stat().st_mtime)
        except OSError:
            pass
        try:
            convs_dir = self.home / "conversations"
            if convs_dir.is_dir():
                mtimes = [p.stat().st_mtime for p in convs_dir.glob("*.db")]
                if mtimes:
                    hist_ts = float(max(mtimes))
        except OSError:
            pass
        return {"state_written": state_ts, "history_written": hist_ts}

    def cloud_tasks(self) -> int | None:
        return None

    def elsewhere(self, path) -> "LocalSource":
        return LocalSource(path, chains=self.chains)


class CombinedSource:
    """Delegate Codex label lookups while exposing discovered Antigravity home readers."""

    def __init__(self, primary, extras: dict[str, tuple[str, object]]):
        self._primary = primary
        self._extras = dict(extras)

    def identity(self, thread_id: str) -> dict:
        if self._primary is None:
            return {"name": None, "project": None, "cwd_basename": None}
        return self._primary.identity(thread_id)

    def elsewhere(self, path):
        if self._primary is None:
            return LocalSource(path)
        return self._primary.elsewhere(path)

    def extra_home(self, home_key: str):
        return self._extras.get(home_key)


def discover_sources(*, env=None, explicit_root=None, codex_home_overridden: bool = False,
                     settings: dict | None = None) -> dict[str, tuple[str, LocalSource]]:
    """Discover Antigravity homes (auto-discovered + custom) and build ``{home_key: (alias, LocalSource)}``."""
    cfg = settings if isinstance(settings, dict) else {}
    auto_discover = bool(cfg.get(antigravity_homes.AUTO_DISCOVER, True))
    found: dict[str, tuple[str, LocalSource]] = {}
    if auto_discover:
        for path, alias in discover_homes(env=env, explicit_root=explicit_root,
                                          codex_home_overridden=codex_home_overridden):
            try:
                key = homes_module.key(str(path))
                found[key] = (alias, LocalSource(path, kind=home_kind(path)))
            except (OSError, ValueError, RuntimeError):
                continue
    for entry in antigravity_homes.coerce(cfg.get(antigravity_homes.FIELD, []), []):
        try:
            path = Path(entry["path"])
            if not path.is_dir():
                continue
            key = homes_module.key(str(path))
            found.setdefault(key, (entry["alias"], LocalSource(path, kind=home_kind(path))))
        except (OSError, ValueError, RuntimeError):
            continue
    return found


def attach_labels(primary, *, env=None, explicit_root=None, codex_home_overridden: bool = False,
                  settings: dict | None = None):
    """Attach Antigravity home label lookup to ``primary`` when any Antigravity homes exist."""
    extras = discover_sources(env=env, explicit_root=explicit_root,
                              codex_home_overridden=codex_home_overridden, settings=settings)
    return CombinedSource(primary, extras) if extras else primary
