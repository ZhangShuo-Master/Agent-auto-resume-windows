"""Bounded wire-format protobuf decoder for Antigravity step metadata and errors."""
from __future__ import annotations

from datetime import datetime, timezone

from ..domain.states import EPOCH_USAGE, epoch

MAX_BLOB_BYTES = 262144
MAX_DEPTH = 4

# Step status & type enums observed in Antigravity conversations/<uuid>.db
STEP_TYPE_USER_INPUT = 14
STEP_TYPE_PLANNER_RESPONSE = 15
STEP_TYPE_ERROR_MESSAGE = 17
STEP_TYPE_RUN_COMMAND = 21
STEP_TYPE_CHECKPOINT = 23
STEP_TYPE_MCP_TOOL = 38
STEP_TYPE_NOTIFY_USER = 82
STEP_TYPE_FILE_CHANGE = 86
STEP_TYPE_SYSTEM_MESSAGE = 101
STEP_TYPE_EDIT_NOTEBOOK = 126
STEP_TYPE_WRITE_BLOB = 128
STEP_TYPE_GENERIC = 132

PROGRESS_STEP_TYPES = frozenset({
    STEP_TYPE_PLANNER_RESPONSE,
    STEP_TYPE_RUN_COMMAND,
    STEP_TYPE_MCP_TOOL,
    STEP_TYPE_FILE_CHANGE,
    STEP_TYPE_EDIT_NOTEBOOK,
    STEP_TYPE_WRITE_BLOB,
    STEP_TYPE_GENERIC,
})

STEP_STATUS_UNSPECIFIED = 0
STEP_STATUS_PENDING = 1
STEP_STATUS_RUNNING = 2
STEP_STATUS_DONE = 3
STEP_STATUS_INVALID = 4
STEP_STATUS_CLEARED = 5
STEP_STATUS_CANCELED = 6
STEP_STATUS_ERROR = 7
STEP_STATUS_GENERATING = 8
STEP_STATUS_WAITING = 9
STEP_STATUS_QUEUED = 11
STEP_STATUS_INTERRUPTED = 12

IN_PROGRESS_STEP_STATUSES = frozenset({
    STEP_STATUS_PENDING,
    STEP_STATUS_RUNNING,
    STEP_STATUS_GENERATING,
    STEP_STATUS_WAITING,
})

SOURCE_MODEL = 2
SOURCE_USER_IMPLICIT = 3
SOURCE_USER_EXPLICIT = 4
SOURCE_SYSTEM = 5
SOURCE_SYSTEM_SDK = 6


def _read_varint(buf: bytes, idx: int) -> tuple[int | None, int]:
    value = 0
    shift = 0
    limit = len(buf)
    while idx < limit and shift <= 63:
        byte = buf[idx]
        idx += 1
        value |= (byte & 0x7F) << shift
        if not (byte & 0x80):
            return value, idx
        shift += 7
    return None, idx


def parse_wire(buf: bytes | memoryview | None, *, max_bytes: int = MAX_BLOB_BYTES) -> dict[int, list[tuple[int, object]]]:
    """Parse protobuf top-level wire tags without external dependencies.

    Returns ``{field_number: [(wire_type, value), ...]}`` where:
    - wire_type 0 (varint) -> int
    - wire_type 2 (length-delimited) -> bytes
    - wire_type 1 / 5 (64-bit / 32-bit) -> bytes
    """
    if not buf:
        return {}
    raw = bytes(buf)
    if len(raw) > max_bytes:
        return {}
    fields: dict[int, list[tuple[int, object]]] = {}
    idx = 0
    limit = len(raw)
    while idx < limit:
        tag, idx = _read_varint(raw, idx)
        if tag is None or tag == 0:
            break
        field_num = tag >> 3
        wire_type = tag & 0x07
        if field_num <= 0:
            break
        if wire_type == 0:
            val, idx = _read_varint(raw, idx)
            if val is None:
                break
            fields.setdefault(field_num, []).append((0, val))
        elif wire_type == 1:
            if idx + 8 > limit:
                break
            fields.setdefault(field_num, []).append((1, raw[idx:idx + 8]))
            idx += 8
        elif wire_type == 2:
            length, idx = _read_varint(raw, idx)
            if length is None or idx + length > limit:
                break
            fields.setdefault(field_num, []).append((2, raw[idx:idx + length]))
            idx += length
        elif wire_type == 5:
            if idx + 4 > limit:
                break
            fields.setdefault(field_num, []).append((5, raw[idx:idx + 4]))
            idx += 4
        else:
            break
    return fields


def decode_timestamp(blob: bytes | None) -> float | None:
    """Decode google Timestamp protobuf ``{seconds=1, nanos=2}`` to UTC epoch float."""
    if not blob:
        return None
    fields = parse_wire(blob, max_bytes=64)
    sec_vals = fields.get(1)
    if not sec_vals or sec_vals[0][0] != 0:
        return None
    seconds = int(sec_vals[0][1])
    nanos = 0
    nano_vals = fields.get(2)
    if nano_vals and nano_vals[0][0] == 0:
        nanos = int(nano_vals[0][1])
    if not epoch(seconds, *EPOCH_USAGE, integer=True):  # ignore sentinel year-0001 or implausible dates
        return None
    if not 0 <= nanos < 1_000_000_000:
        nanos = 0
    return round(seconds + nanos / 1_000_000_000.0, 6)


def parse_iso_timestamp(value: str | None) -> float | None:
    """Parse RFC 3339 timestamp strings emitted in transcript JSONL or RPC responses."""
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(text)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    ts = dt.timestamp()
    if not epoch(ts, *EPOCH_USAGE):
        return None
    return round(ts, 6)


def _first_bytes(fields: dict, num: int) -> bytes | None:
    for wt, val in fields.get(num, ()):
        if wt == 2 and isinstance(val, (bytes, bytearray)):
            return bytes(val)
    return None


def _first_int(fields: dict, num: int) -> int | None:
    for wt, val in fields.get(num, ()):
        if wt == 0 and isinstance(val, int):
            return val
    return None


def _first_str(fields: dict, num: int) -> str | None:
    raw = _first_bytes(fields, num)
    if raw is None:
        return None
    try:
        return raw.decode("utf-8", errors="replace")
    except Exception:
        return None


def decode_metadata(blob: bytes | None) -> dict:
    """Extract lifecycle fields from ``CortexStepMetadata``."""
    out = {
        "created_at": None,
        "started_at": None,
        "completed_at": None,
        "finished_generating_at": None,
        "viewable_at": None,
        "source": None,
        "execution_id": None,
        "generator_model": None,
        "requested_model": None,
        "total_tokens": None,
    }
    if not blob:
        return out
    fields = parse_wire(blob)
    for num, name in ((1, "created_at"), (6, "viewable_at"), (7, "finished_generating_at"),
                      (8, "completed_at"), (32, "started_at")):
        ts = decode_timestamp(_first_bytes(fields, num))
        if ts is not None:
            out[name] = ts
    out["source"] = _first_int(fields, 3)
    exec_id = _first_str(fields, 12)
    if isinstance(exec_id, str) and len(exec_id) == 36:
        out["execution_id"] = exec_id.lower()
    out["generator_model"] = _first_int(fields, 11)
    out["requested_model"] = _first_int(fields, 13)
    usage_blob = _first_bytes(fields, 9)
    if usage_blob:
        usage_fields = parse_wire(usage_blob, max_bytes=4096)
        in_tok = _first_int(usage_fields, 1) or 0
        out_tok = _first_int(usage_fields, 2) or 0
        cache_tok = _first_int(usage_fields, 3) or 0
        total = in_tok + out_tok + cache_tok
        if total > 0:
            out["total_tokens"] = total
    return out


def decode_error_details(blob: bytes | None) -> dict:
    """Decode ``CortexErrorDetails`` wire bytes into structured fields."""
    out = {
        "user_error_message": None,
        "short_error": None,
        "full_error": None,
        "is_benign": False,
        "error_code": None,
        "model_error_message": None,
        "rpc_error_details": [],
    }
    if not blob:
        return out
    fields = parse_wire(blob)
    out["user_error_message"] = _first_str(fields, 1)
    out["short_error"] = _first_str(fields, 2)
    out["full_error"] = _first_str(fields, 3)
    benign = _first_int(fields, 4)
    out["is_benign"] = bool(benign) if benign is not None else False
    out["error_code"] = _first_int(fields, 7)
    out["model_error_message"] = _first_str(fields, 9)
    rpc_list = []
    for wt, val in fields.get(10, ()):
        if wt == 2 and isinstance(val, (bytes, bytearray)):
            rpc_list.append(bytes(val).decode("utf-8", errors="replace"))
    out["rpc_error_details"] = rpc_list
    return out


def decode_step_error(step_payload: bytes | None, error_details: bytes | None = None) -> dict:
    """Return merged ``CortexErrorDetails`` from ``steps.error_details`` or ``Step.24.3``."""
    if error_details:
        decoded = decode_error_details(error_details)
        if any(decoded.get(k) for k in ("error_code", "short_error", "user_error_message",
                                        "model_error_message", "full_error", "rpc_error_details")) or decoded["is_benign"]:
            return decoded
    if step_payload:
        step_fields = parse_wire(step_payload)
        err_msg_blob = _first_bytes(step_fields, 24)
        if err_msg_blob:
            err_msg_fields = parse_wire(err_msg_blob)
            nested_err = _first_bytes(err_msg_fields, 3)
            if nested_err:
                return decode_error_details(nested_err)
    return decode_error_details(error_details)


def decode_step_metadata(step_payload: bytes | None, metadata_blob: bytes | None = None) -> dict:
    """Decode step metadata preferring the dedicated column and falling back to ``Step.5``."""
    meta = decode_metadata(metadata_blob)
    if meta["execution_id"] is None and meta["created_at"] is None and step_payload:
        step_fields = parse_wire(step_payload)
        nested = _first_bytes(step_fields, 5)
        if nested:
            return decode_metadata(nested)
    return meta


def user_input_marker_info(step_payload: bytes | None, markers) -> tuple[set[str], str | None, bool]:
    """Inspect ``Step.19 (user_input)`` for matching markers without returning prompt text.

    Returns ``(matched_markers, client_message_id, has_text)``.
    """
    matched: set[str] = set()
    if not step_payload:
        return matched, None, False
    step_fields = parse_wire(step_payload)
    ui_blob = _first_bytes(step_fields, 19)
    if not ui_blob:
        return matched, None, False
    ui_fields = parse_wire(ui_blob)
    texts: list[str] = []
    for num in (1, 2):
        text = _first_str(ui_fields, num)
        if text:
            texts.append(text)
    for wt, item_blob in ui_fields.get(3, ()):
        if wt == 2 and isinstance(item_blob, (bytes, bytearray)):
            item_fields = parse_wire(bytes(item_blob), max_bytes=65536)
            item_text = _first_str(item_fields, 1)
            if item_text:
                texts.append(item_text)
    client_id = _first_str(ui_fields, 19)
    if client_id is not None:
        client_id = client_id.strip() or None
    joined = "\n".join(texts)
    for marker in markers:
        if not isinstance(marker, str) or not marker:
            continue
        if marker in joined or (client_id and client_id == marker):
            matched.add(marker)
    return matched, client_id, bool(texts or client_id)
