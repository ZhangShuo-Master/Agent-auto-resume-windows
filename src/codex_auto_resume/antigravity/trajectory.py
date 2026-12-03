"""Trajectory step & transcript decoding helpers for Antigravity history sources."""
from __future__ import annotations

import json
from pathlib import Path
import urllib.parse
import uuid

from ..domain import ids
from ..domain.states import EPOCH_CODEX, epoch
from .failures import classify_failure, synthetic_error_json
from .protobuf_lite import (
    IN_PROGRESS_STEP_STATUSES,
    PROGRESS_STEP_TYPES,
    STEP_STATUS_CANCELED,
    STEP_STATUS_CLEARED,
    STEP_STATUS_DONE,
    STEP_STATUS_ERROR,
    STEP_STATUS_INTERRUPTED,
    STEP_STATUS_QUEUED,
    STEP_TYPE_ERROR_MESSAGE,
    STEP_TYPE_PLANNER_RESPONSE,
    STEP_TYPE_USER_INPUT,
    decode_step_error,
    decode_step_metadata,
    parse_iso_timestamp,
    user_input_marker_info,
)

_TURN_NAMESPACE = uuid.UUID("a4b8f19e-6c92-4853-8a74-5e6c3a447901")
_QUEUE_NAMESPACE = uuid.UUID("b9d2c710-33a4-4f2d-9f0a-7c9f2304d812")
_LABEL_LIMIT = 160
_MAX_TRANSCRIPT_BYTES = 16 * 1024 * 1024


def turn_uuid(thread_id: str, start_ordinal: int) -> str:
    """Deterministic canonical UUID for an Antigravity turn starting at ``start_ordinal``."""
    return str(uuid.uuid5(_TURN_NAMESPACE, f"{thread_id}:{int(start_ordinal)}"))


def queue_uuid(thread_id: str, step_idx: int) -> str:
    """Deterministic canonical UUID for a queued Antigravity step ``step_idx``."""
    return str(uuid.uuid5(_QUEUE_NAMESPACE, f"{thread_id}:{int(step_idx)}"))


def label_text(value) -> str | None:
    if not isinstance(value, str):
        return None
    line = " ".join(value.split()).strip()
    return line[:_LABEL_LIMIT] if line else None


def uri_to_path(uri: str | None) -> str | None:
    if not isinstance(uri, str) or not uri.strip():
        return None
    text = uri.strip()
    if text.lower().startswith("file:///"):
        parsed = urllib.parse.urlparse(text)
        raw_path = urllib.parse.unquote(parsed.path or "")
        if len(raw_path) >= 3 and raw_path[0] == "/" and raw_path[2] == ":":
            raw_path = raw_path[1:]
        return raw_path.replace("/", "\\") if raw_path else None
    return text


def decode_workspace(workspace_uris_raw) -> str | None:
    if not isinstance(workspace_uris_raw, str) or not workspace_uris_raw.strip():
        return None
    try:
        items = json.loads(workspace_uris_raw)
    except ValueError:
        return None
    if not isinstance(items, list) or not items:
        return None
    return uri_to_path(items[0])


def valid_epoch(ts) -> float | None:
    if type(ts) in (int, float) and epoch(float(ts), *EPOCH_CODEX):
        return float(ts)
    return None


def read_transcript(path: Path) -> tuple[dict[int, dict], dict]:
    meta = {"exists": False, "fresh": True, "max_step_index": -1, "too_large": False, "corrupt": False}
    if not path.is_file():
        return {}, meta
    meta["exists"] = True
    try:
        size = path.stat().st_size
        if size > _MAX_TRANSCRIPT_BYTES:
            meta["too_large"] = True
            meta["fresh"] = False
            return {}, meta
        raw = path.read_bytes()
    except OSError:
        meta["fresh"] = None
        return {}, meta
    if raw and not raw.endswith(b"\n"):
        meta["fresh"] = False
        meta["corrupt"] = True
    by_idx: dict[int, dict] = {}
    for line in raw.decode("utf-8", errors="replace").splitlines():
        if not line.strip():
            continue
        try:
            obj = json.loads(line)
        except ValueError:
            meta["fresh"] = False
            meta["corrupt"] = True
            continue
        if not isinstance(obj, dict):
            continue
        sidx = obj.get("step_index")
        if type(sidx) is int and sidx >= 0:
            meta["max_step_index"] = max(meta["max_step_index"], sidx)
            by_idx[sidx] = obj
    return by_idx, meta


def turn_to_raw(thread_id: str, turn: dict) -> dict:
    err_cls = turn.get("error_classification") or {}
    err_json = None
    if turn["status"] == "failed":
        err_json = synthetic_error_json(err_cls.get("category"), retry_after=err_cls.get("retry_after"))
    return {
        "thread_id": thread_id,
        "turn_id": turn["turn_id"],
        "status": turn["status"],
        "started_at": turn["started_at"],
        "completed_at": turn["completed_at"],
        "rollout_ordinal": turn["ordinal"],
        "error_json": err_json,
    }


def decode_steps_and_turns(thread_id: str, rows, tmap: dict[int, dict], tmeta: dict, markers=()):
    """Decode SQLite `steps` rows and transcript metadata into turns and queued steps."""
    queued: list[dict] = []
    turns: list[dict] = []
    current: dict | None = None
    seen_marker_steps: set[int] = set()
    marker_hits: list[dict] = []
    max_step_idx = -1

    for row in rows:
        idx = row["idx"]
        if type(idx) is not int or idx < 0:
            continue
        max_step_idx = max(max_step_idx, idx)
        st = row["step_type"]
        ss = row["status"]
        payload = row["step_payload"] if "step_payload" in row.keys() else None
        meta = decode_step_metadata(payload, row["metadata"] if "metadata" in row.keys() else None)
        tr = tmap.get(idx, {})
        ts_created = meta["created_at"] or parse_iso_timestamp(tr.get("created_at"))
        ts_started = meta["started_at"] or ts_created
        ts_completed = meta["completed_at"] or meta["finished_generating_at"] or meta["viewable_at"] or ts_created

        if st == STEP_TYPE_USER_INPUT and ss == STEP_STATUS_QUEUED:
            matched, client_id, _ = user_input_marker_info(payload, markers)
            queued.append({
                "idx": idx,
                "queue_id": queue_uuid(thread_id, idx),
                "matched": matched,
                "client_id": client_id if ids.is_client_id(client_id) else None,
                "created_at": ts_created,
            })
            continue

        if ss == STEP_STATUS_CLEARED:
            continue

        if st == STEP_TYPE_USER_INPUT:
            matched, client_id, has_ui_text = user_input_marker_info(payload, markers)
            branded_hit, _cid, _ = user_input_marker_info(payload, (ids.MARKER_PREFIX,))
            if isinstance(tr.get("content"), str):
                tr_text = tr["content"]
                if tr_text.strip():
                    has_ui_text = True
                for m in markers:
                    if isinstance(m, str) and m and m in tr_text:
                        matched.add(m)
                if ids.MARKER_PREFIX in tr_text:
                    branded_hit.add(ids.MARKER_PREFIX)
            is_branded = bool(branded_hit or matched)
            same_turn = (
                current is not None
                and meta["execution_id"] is not None
                and meta["execution_id"] == current.get("execution_id")
            )
            if same_turn:
                current["max_idx"] = idx
                if ts_completed is not None and valid_epoch(ts_completed) is not None:
                    current["last_ts"] = max(current["last_ts"] or 0.0, valid_epoch(ts_completed))
                current["user_steps"].append((idx, bool(matched), client_id))
                if is_branded:
                    current["branded_user_count"] += 1
                elif has_ui_text:
                    current["foreign_user_count"] += 1
                if matched and idx not in seen_marker_steps:
                    seen_marker_steps.add(idx)
                    marker_hits.append({
                        "ordinal": current["ordinal"],
                        "turn_id": current["turn_id"],
                        "step_idx": idx,
                        "matched": set(matched),
                        "client_id": client_id if ids.is_client_id(client_id) else None,
                        "first_unset": not current["has_first_user_text"],
                        "starts_turn": False,
                        "turn": current,
                    })
                continue

            start_idx = idx
            turn_id = turn_uuid(thread_id, start_idx)
            current = {
                "ordinal": start_idx,
                "turn_id": turn_id,
                "execution_id": meta["execution_id"],
                "started_at": valid_epoch(ts_started),
                "completed_at": None,
                "last_ts": valid_epoch(ts_completed or ts_started),
                "status": "inProgress" if ss in IN_PROGRESS_STEP_STATUSES else "completed",
                "has_user_input": True,
                "has_first_user_text": bool(has_ui_text or matched),
                "first_is_ours": bool(matched),
                "user_steps": [(idx, bool(matched), client_id)],
                "foreign_user_count": 0 if matched else (1 if has_ui_text else 0),
                "branded_user_count": 1 if is_branded else 0,
                "progress_before_foreign": False,
                "has_progress": False,
                "error_classification": None,
                "error_step": None,
                "max_idx": idx,
                "tokens": meta.get("total_tokens"),
                "model_num": meta.get("generator_model") or meta.get("requested_model"),
            }
            turns.append(current)
            if matched and idx not in seen_marker_steps:
                seen_marker_steps.add(idx)
                marker_hits.append({
                    "ordinal": current["ordinal"],
                    "turn_id": current["turn_id"],
                    "step_idx": idx,
                    "matched": set(matched),
                    "client_id": client_id if ids.is_client_id(client_id) else None,
                    "first_unset": not current["has_first_user_text"],
                    "starts_turn": True,
                    "turn": current,
                })
            continue

        if current is None:
            start_idx = idx
            current = {
                "ordinal": start_idx,
                "turn_id": turn_uuid(thread_id, start_idx),
                "execution_id": meta["execution_id"],
                "started_at": valid_epoch(ts_started),
                "completed_at": None,
                "last_ts": valid_epoch(ts_completed or ts_started),
                "status": "completed",
                "has_user_input": False,
                "has_first_user_text": False,
                "first_is_ours": False,
                "user_steps": [],
                "foreign_user_count": 0,
                "branded_user_count": 0,
                "progress_before_foreign": False,
                "has_progress": False,
                "error_classification": None,
                "error_step": None,
                "max_idx": idx,
                "tokens": meta.get("total_tokens"),
                "model_num": meta.get("generator_model") or meta.get("requested_model"),
            }
            turns.append(current)

        current["max_idx"] = idx
        if ts_completed is not None and valid_epoch(ts_completed) is not None:
            current["last_ts"] = max(current["last_ts"] or 0.0, valid_epoch(ts_completed))
        if meta.get("total_tokens"):
            current["tokens"] = meta["total_tokens"]
        if meta.get("generator_model") or meta.get("requested_model"):
            current["model_num"] = meta.get("generator_model") or meta.get("requested_model")

        if st in PROGRESS_STEP_TYPES and ss in (STEP_STATUS_DONE, STEP_STATUS_ERROR, *IN_PROGRESS_STEP_STATUSES):
            if st != STEP_TYPE_PLANNER_RESPONSE or ss == STEP_STATUS_DONE or bool(tr.get("content")):
                current["has_progress"] = True
                if current["foreign_user_count"] == 0:
                    current["progress_before_foreign"] = True
            if ss == STEP_STATUS_DONE and current["error_classification"] is not None:
                current["error_classification"] = None
                current["error_step"] = None

        if ss in IN_PROGRESS_STEP_STATUSES:
            current["status"] = "inProgress"
            current["completed_at"] = None
            current["error_classification"] = None
            continue

        if st == STEP_TYPE_ERROR_MESSAGE or ss == STEP_STATUS_ERROR:
            err_blob = row["error_details"] if "error_details" in row.keys() else None
            err_details = decode_step_error(payload, err_blob)
            tr_err = tr.get("error") if isinstance(tr.get("error"), str) else None
            end_ts = valid_epoch(ts_completed or ts_started)
            classified = classify_failure(err_details, step_status=ss, transcript_error=tr_err, completed_at=end_ts)
            if classified["status"] == "failed":
                current["status"] = "failed"
                current["completed_at"] = end_ts
                current["error_classification"] = classified
                current["error_step"] = (err_details, end_ts)
            elif classified["status"] == "interrupted":
                current["status"] = "interrupted"
                current["completed_at"] = end_ts
                current["error_classification"] = None
            continue

        if ss in (STEP_STATUS_CANCELED, STEP_STATUS_INTERRUPTED):
            current["status"] = "interrupted"
            current["completed_at"] = valid_epoch(ts_completed or ts_started)
            current["error_classification"] = None
        elif current["error_classification"] is None:
            if current["status"] != "inProgress" or st == STEP_TYPE_PLANNER_RESPONSE:
                current["status"] = "completed"
                current["completed_at"] = valid_epoch(ts_completed or ts_started)

    for t in turns:
        if t["status"] == "inProgress":
            t["completed_at"] = None
        elif t["completed_at"] is None:
            t["completed_at"] = t["last_ts"] or t["started_at"]

    return turns, queued, marker_hits, max_step_idx, tmeta
