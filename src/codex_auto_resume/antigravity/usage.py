"""Antigravity quota parsing for RetrieveUserQuotaSummary RPC and `agy usage --json`."""
from __future__ import annotations

import json
import math
import os
from pathlib import Path
import subprocess

from ..domain import usage as readings
from ..win.kernel import NO_WINDOW
from .protobuf_lite import parse_iso_timestamp

_GROUP_TO_BUCKET = {
    "gemini": "premium",
    "3p": "other",
    "claude": "other",
    "gpt": "other",
}
_WINDOW_MINUTES = {
    "5h": 300,
    "primary": 300,
    "weekly": 10080,
    "secondary": 10080,
}


def _group_bucket(group: dict) -> str:
    label = str(group.get("label") or group.get("name") or "").lower()
    if "gemini" in label:
        return "premium"
    if "claude" in label or "gpt" in label or "3p" in label:
        return "other"
    for item in (group.get("buckets") or group.get("windows") or ()):
        bid = str((item or {}).get("id") or (item or {}).get("bucket_id") or (item or {}).get("bucketId") or "").lower()
        for key, bucket in _GROUP_TO_BUCKET.items():
            if bid.startswith(key):
                return bucket
    return "other"


def _window_slot(entry: dict) -> tuple[str, int] | None:
    win = str(entry.get("window") or "").strip().lower()
    bid = str(entry.get("id") or entry.get("bucket_id") or entry.get("bucketId") or "").strip().lower()
    if win in ("5h", "primary") or bid.endswith("-5h"):
        return "primary", _WINDOW_MINUTES["5h"]
    if win in ("weekly", "secondary") or bid.endswith("-weekly"):
        return "secondary", _WINDOW_MINUTES["weekly"]
    return None


def _extract_groups(payload: dict | None) -> list | None:
    if not isinstance(payload, dict):
        return None
    if isinstance(payload.get("groups"), list):
        return payload["groups"]
    resp = payload.get("response")
    if isinstance(resp, dict) and isinstance(resp.get("groups"), list):
        return resp["groups"]
    cmd = payload.get("command")
    if isinstance(cmd, dict) and isinstance(cmd.get("data"), dict) and isinstance(cmd["data"].get("groups"), list):
        return cmd["data"]["groups"]
    data = payload.get("data")
    if isinstance(data, dict) and isinstance(data.get("groups"), list):
        return data["groups"]
    return None


def _extract_model_configs(payload: dict | None) -> list | None:
    if not isinstance(payload, dict):
        return None
    if isinstance(payload.get("clientModelConfigs"), list):
        return payload["clientModelConfigs"]
    for container_key in ("cascadeModelConfigData",):
        block = payload.get(container_key)
        if isinstance(block, dict) and isinstance(block.get("clientModelConfigs"), list):
            return block["clientModelConfigs"]
    for parent_key in ("userStatus", "response"):
        parent = payload.get(parent_key)
        if isinstance(parent, dict):
            block = parent.get("cascadeModelConfigData")
            if isinstance(block, dict) and isinstance(block.get("clientModelConfigs"), list):
                return block["clientModelConfigs"]
    return None


def model_pool_for(model_name: str | None) -> str | None:
    """Classify a model name into Antigravity quota pool (``'premium'`` vs ``'other'``)."""
    if not isinstance(model_name, str) or not model_name.strip():
        return None
    lower = model_name.strip().lower()
    if "gemini" in lower:
        return "premium"
    if any(tok in lower for tok in ("claude", "gpt", "3p", "o1", "o3", "o4", "sonnet", "opus", "haiku")):
        return "other"
    return None


def _valid_fraction(entry: dict) -> float | None:
    if not isinstance(entry, dict):
        return None
    frac = entry.get("remaining_fraction") if "remaining_fraction" in entry else entry.get("remainingFraction")
    if type(frac) not in (int, float) or isinstance(frac, bool) or not math.isfinite(frac):
        return None
    if not 0.0 <= float(frac) <= 1.0:
        return None
    return float(frac)


def _model_config_bucket(entry: dict) -> str:
    model_obj = entry.get("modelOrAlias") if isinstance(entry.get("modelOrAlias"), dict) else {}
    for cand in (entry.get("label"), model_obj.get("alias"), model_obj.get("model"), entry.get("model"),
                 entry.get("modelId")):
        pool = model_pool_for(cand)
        if pool is not None:
            return pool
    return "other"


def _model_config_slot(entry: dict, qinfo: dict) -> tuple[str, int]:
    for probe in (qinfo, entry):
        slot_info = _window_slot(probe)
        if slot_info is not None:
            return slot_info
    hint = f"{qinfo.get('window', '')} {entry.get('label', '')}".lower()
    if "weekly" in hint or "secondary" in hint:
        return "secondary", _WINDOW_MINUTES["weekly"]
    return "primary", _WINDOW_MINUTES["5h"]


def scope_reading(reading: dict | None, pool: str | None) -> dict:
    """Scope an already-normalized usage reading dict to ``pool`` (fail-closed if absent)."""
    if pool is None or not isinstance(reading, dict) or reading.get("available") is None:
        return reading if isinstance(reading, dict) else {
            "available": None, "reset_at": None, "limit_type": "unknown", "reason": "usage_unknown", "windows": []
        }
    windows = reading.get("windows") or []
    matching = [w for w in windows if isinstance(w, dict) and w.get("bucket") == pool]
    if not matching:
        return {
            "available": None,
            "reset_at": None,
            "limit_type": pool,
            "reason": "usage_unknown",
            "windows": windows,
        }
    exhausted = [w for w in matching if float(w.get("used_percent") or 0.0) >= 100.0]
    if exhausted:
        resets = [float(w["reset_at"]) for w in exhausted if w.get("reset_at") is not None]
        return {
            "available": False,
            "reset_at": max(resets) if resets else None,
            "limit_type": pool,
            "reason": "quota_exhausted",
            "windows": windows,
        }
    return {
        "available": True,
        "reset_at": None,
        "limit_type": pool,
        "reason": "ok",
        "windows": windows,
    }


def parse_usage(payload: dict | None, *, pool: str | None = None) -> dict:
    """Normalize Antigravity quota summary into the upstream Engine usage structure."""
    unknown = {"available": None, "reset_at": None, "limit_type": "unknown",
               "reason": "usage_unknown", "windows": []}
    groups = _extract_groups(payload)
    model_configs = _extract_model_configs(payload) if groups is None else None
    if (not isinstance(groups, list) or not groups) and (not isinstance(model_configs, list) or not model_configs):
        return unknown

    windows: list[dict] = []
    seen_pairs: set[tuple[str, str]] = set()
    blocked_resets: list[float] = []
    blocked_any = False
    matched_pool = False

    if isinstance(groups, list) and groups:
        for group in groups:
            if not isinstance(group, dict):
                return unknown
            bucket = _group_bucket(group)
            raw_windows = group.get("buckets") if "buckets" in group else group.get("windows")
            if not isinstance(raw_windows, list):
                return unknown
            for entry in raw_windows:
                if not isinstance(entry, dict):
                    return unknown
                slot_info = _window_slot(entry)
                if slot_info is None:
                    continue
                slot, minutes = slot_info
                if (bucket, slot) in seen_pairs:
                    continue
                seen_pairs.add((bucket, slot))
                float_frac = _valid_fraction(entry)
                if float_frac is None:
                    return unknown
                used_percent = round(max(0.0, min(100.0, (1.0 - float_frac) * 100.0)), 2)
                raw_reset = entry.get("reset_time") if "reset_time" in entry else entry.get("resetTime")
                reset_ts = parse_iso_timestamp(raw_reset)
                reset_int = int(reset_ts) if reset_ts is not None else None
                windows.append({
                    "bucket": bucket,
                    "window": slot,
                    "used_percent": used_percent,
                    "window_minutes": minutes,
                    "reset_at": reset_int,
                })
                if pool is None or bucket == pool:
                    matched_pool = True
                    if float_frac <= 0.0:
                        blocked_any = True
                        if reset_ts is not None:
                            blocked_resets.append(float(reset_ts))
    else:
        buckets: dict[tuple[str, str], dict] = {}
        for entry in model_configs:
            if not isinstance(entry, dict):
                return unknown
            qinfo = entry.get("quotaInfo") if "quotaInfo" in entry else entry.get("quota_info")
            if qinfo is None:
                continue
            float_frac = _valid_fraction(qinfo)
            if float_frac is None:
                return unknown
            bucket = _model_config_bucket(entry)
            slot, minutes = _model_config_slot(entry, qinfo)
            raw_reset = qinfo.get("reset_time") if "reset_time" in qinfo else qinfo.get("resetTime")
            reset_ts = parse_iso_timestamp(raw_reset)
            state = buckets.setdefault(
                (bucket, slot),
                {"minutes": minutes, "min_frac": float_frac, "blocked": False,
                 "blocked_resets": [], "all_resets": []},
            )
            state["min_frac"] = min(state["min_frac"], float_frac)
            if float_frac <= 0.0:
                state["blocked"] = True
                if reset_ts is not None:
                    state["blocked_resets"].append(float(reset_ts))
            if reset_ts is not None:
                state["all_resets"].append(float(reset_ts))

        if not buckets:
            return unknown
        for (bucket, slot), st in buckets.items():
            used_percent = round(max(0.0, min(100.0, (1.0 - st["min_frac"]) * 100.0)), 2)
            chosen_reset = (
                max(st["blocked_resets"]) if st["blocked_resets"]
                else (max(st["all_resets"]) if st["all_resets"] else None)
            )
            windows.append({
                "bucket": bucket,
                "window": slot,
                "used_percent": used_percent,
                "window_minutes": st["minutes"],
                "reset_at": int(chosen_reset) if chosen_reset is not None else None,
            })
            if pool is None or bucket == pool:
                matched_pool = True
                if st["blocked"]:
                    blocked_any = True
                    blocked_resets.extend(st["blocked_resets"])

    validated = readings.windows_of({"windows": windows})
    if validated is None:
        return unknown
    if pool is not None and not matched_pool:
        return {
            "available": None,
            "reset_at": None,
            "limit_type": pool,
            "reason": "usage_unknown",
            "windows": validated,
        }
    if blocked_any:
        return {
            "available": False,
            "reset_at": max(blocked_resets) if blocked_resets else None,
            "limit_type": pool or "all",
            "reason": "quota_exhausted",
            "windows": validated,
        }
    return {
        "available": True,
        "reset_at": None,
        "limit_type": pool or "all",
        "reason": "ok",
        "windows": validated,
    }


def run_agy_usage(agy_exe: Path, *, timeout: float = 8.0) -> dict:
    """Invoke ``agy.exe usage --json`` with telemetry disabled and hidden console."""
    env = dict(os.environ)
    env["ANTIGRAVITY_DISABLE_TELEMETRY"] = "1"
    proc = subprocess.run(
        [str(agy_exe), "usage", "--json"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        check=False,
        stdin=subprocess.DEVNULL,
        shell=False,
        creationflags=NO_WINDOW,
        env=env,
    )
    if proc.returncode != 0 or not proc.stdout.strip():
        raise RuntimeError("agy_usage_failed")
    parsed = json.loads(proc.stdout)
    if not isinstance(parsed, dict):
        raise RuntimeError("agy_usage_invalid_json")
    return parsed
