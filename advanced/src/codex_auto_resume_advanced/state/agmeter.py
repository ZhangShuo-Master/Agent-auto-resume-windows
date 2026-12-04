# ADVANCED-EDITION-CODE: in the advanced edition's archive, never the standard one's.
"""Proactive Antigravity usage meter persistence (sidecar JSON, numbers & closed pool names only)."""
from __future__ import annotations

import json
import math
import os
from pathlib import Path
import tempfile

from codex_auto_resume import config

FILE_NAME = "antigravity-meter.json"
BUCKETS = ("premium", "other")
MAX_MINUTES = 100800
MAX_BYTES = 8192


def file_path(state_dir: str | Path) -> Path:
    return Path(state_dir) / FILE_NAME


def _valid_number(value) -> bool:
    return type(value) in (int, float) and math.isfinite(value) and value >= 0


def _valid_int(value, *, minimum: int = 0, maximum: int | None = None) -> bool:
    if type(value) is not int or value < minimum:
        return False
    return maximum is None or value <= maximum


def _valid_row(row: dict) -> dict | None:
    if not isinstance(row, dict):
        return None
    bucket = row.get("bucket")
    minutes = row.get("minutes") if "minutes" in row else row.get("window_minutes")
    used = row.get("used_percent")
    reset_at = row.get("reset_at")
    read_at = row.get("read_at")
    warned_reset_at = row.get("warned_reset_at")
    warned_at = row.get("warned_at")
    if bucket not in BUCKETS or not _valid_int(minutes, minimum=1, maximum=MAX_MINUTES):
        return None
    if not _valid_number(used):
        return None
    if reset_at is not None and not _valid_int(reset_at, minimum=0):
        return None
    if read_at is not None and not _valid_number(read_at):
        return None
    if warned_reset_at is not None and not _valid_int(warned_reset_at, minimum=0):
        return None
    if warned_at is not None and not _valid_number(warned_at):
        return None
    return {
        "bucket": bucket,
        "minutes": minutes,
        "used_percent": float(used),
        "reset_at": reset_at,
        "read_at": float(read_at) if read_at is not None else None,
        "warned_reset_at": warned_reset_at,
        "warned_at": float(warned_at) if warned_at is not None else None,
    }


def _usable_file(path: Path) -> bool:
    try:
        return (
            path.is_file()
            and not config.is_link(path)
            and not config.is_link(path.parent)
            and path.stat().st_size <= MAX_BYTES
        )
    except OSError:
        return False


def _write_atomic(path: Path, rows: dict[tuple[str, int], dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if config.is_link(path) or config.is_link(path.parent):
        return
    payload = [rows[key] for key in sorted(rows)]
    fd, tmp_name = tempfile.mkstemp(prefix="agmeter.", suffix=".tmp", dir=str(path.parent))
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(payload, stream, separators=(",", ":"), allow_nan=False)
        os.replace(tmp_path, path)
    finally:
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass


def load(state_dir: str | Path | None) -> dict[tuple[str, int], dict]:
    """Load validated ``{(bucket, minutes): row}`` from ``antigravity-meter.json``."""
    if not state_dir:
        return {}
    path = file_path(state_dir)
    if not _usable_file(path):
        return {}
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError, RecursionError, MemoryError):
        return {}
    if not isinstance(raw, list):
        return {}
    rows: dict[tuple[str, int], dict] = {}
    for entry in raw:
        clean = _valid_row(entry)
        if clean is not None:
            rows[(clean["bucket"], clean["minutes"])] = clean
    return rows


def save(state_dir: str | Path, windows, *, at: float) -> int:
    """Persist validated Antigravity windows atomically, preserving prior warning marks."""
    if not _valid_number(at):
        return 0
    path = file_path(state_dir)
    existing = load(state_dir)
    kept: dict[tuple[str, int], dict] = {}
    for window in windows or ():
        if not isinstance(window, dict):
            continue
        candidate = {
            "bucket": window.get("bucket"),
            "minutes": window.get("window_minutes") if "window_minutes" in window else window.get("minutes"),
            "used_percent": window.get("used_percent"),
            "reset_at": window.get("reset_at"),
            "read_at": float(at),
            "warned_reset_at": None,
            "warned_at": None,
        }
        clean = _valid_row(candidate)
        if clean is None:
            continue
        key = (clean["bucket"], clean["minutes"])
        prior = existing.get(key)
        if prior is not None:
            clean["warned_reset_at"] = prior["warned_reset_at"]
            clean["warned_at"] = prior["warned_at"]
        if key not in kept or clean["used_percent"] > kept[key]["used_percent"]:
            kept[key] = clean
    _write_atomic(path, kept)
    return len(kept)


def mark_warned(state_dir: str | Path, bucket: str, minutes: int, warned_reset_at: int, *, at: float) -> bool:
    """Record that a warning for ``(bucket, minutes, warned_reset_at)`` was raised at ``at``."""
    if bucket not in BUCKETS or not _valid_int(minutes, minimum=1, maximum=MAX_MINUTES):
        return False
    if not _valid_int(warned_reset_at, minimum=0) or not _valid_number(at):
        return False
    path = file_path(state_dir)
    rows = load(state_dir)
    row = rows.get((bucket, minutes))
    if row is None:
        return False
    row["warned_reset_at"] = warned_reset_at
    row["warned_at"] = float(at)
    _write_atomic(path, rows)
    return True


def clear(state_dir: str | Path | None) -> None:
    """Delete ``antigravity-meter.json`` if present."""
    if not state_dir:
        return
    path = file_path(state_dir)
    try:
        if path.exists() or path.is_symlink():
            path.unlink()
    except OSError:
        pass
