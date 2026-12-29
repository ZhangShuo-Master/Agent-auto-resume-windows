"""Failure normalization for Antigravity error steps and transcripts.

Classifies Antigravity errors into closed upstream categories before building
sanitized ``error_json`` descriptors for ``codex.detect``. Raw provider/user
error prose never leaves this module.
"""
from __future__ import annotations

import json
import re

from .. import failures as core_failures
from .protobuf_lite import (STEP_STATUS_CANCELED, STEP_STATUS_INTERRUPTED,
                            parse_iso_timestamp)

_QUOTA_PATTERNS = re.compile(
    r"quota[_\s-]*(?:exhausted|reached|exceeded)|usage\s*limit|"
    r"session\s*limit|weekly\s*limit|resets?\s+in\b",
    re.I,
)
_RATE_LIMIT_PATTERNS = re.compile(
    r"\b(?:too\s+many\s+requests|rate[_\s-]*limit|resource[_\s-]*exhausted)\b",
    re.I,
)
_SERVER_5XX_PATTERNS = re.compile(
    r"\b(?:internal\s+server\s+error|service\s+unavailable|bad\s+gateway|"
    r"gateway\s+timeout|overloaded|upstream\s+(?:error|unavailable)|50[0234])\b",
    re.I,
)
_TIMEOUT_PATTERNS = re.compile(
    r"\b(?:deadline[_\s-]*exceeded|timed?\s*out|request\s+timeout|408)\b",
    re.I,
)
_NETWORK_PATTERNS = re.compile(
    r"\b(?:econnreset|econnrefused|connection\s+(?:reset|refused|closed|aborted)|"
    r"broken\s+pipe|tls\s+handshake|dns\s+(?:error|failure))\b",
    re.I,
)
_STREAM_PATTERNS = re.compile(
    r"\b(?:stream\s+(?:disconnected|interrupted|ended\s+unexpectedly)|incomplete\s+stream|unexpected\s+eof)\b",
    re.I,
)
_AUTH_PATTERNS = re.compile(r"\b(?:unauthorized|unauthenticated|invalid\s+credentials|401|403)\b", re.I)
_INVALID_PATTERNS = re.compile(r"\b(?:invalid[_\s-]*argument|bad\s+request|context\s*(?:length|window)|400)\b", re.I)

_DURATION_PART = re.compile(r"(\d+(?:\.\d+)?)\s*([hms])", re.I)
_RESET_IN_TEXT = re.compile(r"resets?\s+in\s+([0-9hms.\s]+)", re.I)


def parse_duration_seconds(text: str | None) -> float | None:
    """Parse Go/gRPC duration strings such as ``'26m35.27s'`` or ``'1595.27s'``."""
    if not isinstance(text, str) or not text.strip():
        return None
    total = 0.0
    matched = False
    for amount, unit in _DURATION_PART.findall(text):
        matched = True
        val = float(amount)
        u = unit.lower()
        if u == "h":
            total += val * 3600.0
        elif u == "m":
            total += val * 60.0
        else:
            total += val
    if not matched:
        return None
    if total < 0 or total > 14 * 86400:
        return None
    return round(total, 3)


def extract_reset_and_model(err_details: dict | None, *, completed_at: float | None = None) -> dict:
    """Extract normalized ``reset_at``, ``retry_after``, ``model``, and quota flag."""
    out = {"reset_at": None, "retry_after": None, "model": None, "is_quota": False}
    if not isinstance(err_details, dict):
        return out
    rpc_entries = err_details.get("rpc_error_details") or ()
    for raw_json in rpc_entries:
        if not isinstance(raw_json, str):
            continue
        try:
            obj = json.loads(raw_json)
        except ValueError:
            continue
        if not isinstance(obj, dict):
            continue
        type_url = str(obj.get("@type") or "")
        if type_url.endswith("ErrorInfo"):
            reason = str(obj.get("reason") or "").upper()
            meta = obj.get("metadata") if isinstance(obj.get("metadata"), dict) else {}
            if isinstance(meta.get("model"), str) and meta["model"].strip():
                out["model"] = meta["model"].strip()
            if "QUOTA" in reason or "QUOTA_EXHAUSTED" == reason or "CREDITS_BALANCE" in reason:
                out["is_quota"] = True
            ts = parse_iso_timestamp(meta.get("quotaResetTimeStamp"))
            if ts is not None:
                out["reset_at"] = ts
                out["is_quota"] = True
            delay = parse_duration_seconds(meta.get("quotaResetDelay"))
            if delay is not None:
                if out["reset_at"] is None and isinstance(completed_at, (int, float)):
                    out["reset_at"] = round(float(completed_at) + delay, 3)
                if out["retry_after"] is None:
                    out["retry_after"] = int(max(1, round(delay)))
                out["is_quota"] = True
        elif type_url.endswith("RetryInfo"):
            delay = parse_duration_seconds(obj.get("retryDelay"))
            if delay is not None:
                out["retry_after"] = int(max(1, min(core_failures.MAX_RETRY_AFTER, round(delay))))
    if out["reset_at"] is None and isinstance(completed_at, (int, float)):
        combined = " ".join(str(err_details.get(k) or "") for k in ("user_error_message", "short_error"))
        m = _RESET_IN_TEXT.search(combined)
        if m:
            delay = parse_duration_seconds(m.group(1))
            if delay is not None:
                out["reset_at"] = round(float(completed_at) + delay, 3)
                out["is_quota"] = True
    return out


def classify_failure(err_details: dict | None, *, step_status: int | None = None,
                     transcript_error: str | None = None, completed_at: float | None = None) -> dict:
    """Classify an Antigravity error into closed upstream categories.

    Returns ``{"status", "category", "reset_at", "retry_after", "model", "benign"}``.
    """
    if step_status in (STEP_STATUS_CANCELED, STEP_STATUS_INTERRUPTED):
        return {"status": "interrupted", "category": None, "reset_at": None,
                "retry_after": None, "model": None, "benign": True}

    err = err_details if isinstance(err_details, dict) else {}
    if err.get("is_benign"):
        return {"status": "completed", "category": None, "reset_at": None,
                "retry_after": None, "model": None, "benign": True}

    info = extract_reset_and_model(err, completed_at=completed_at)
    code = err.get("error_code") if type(err.get("error_code")) is int else None
    text_parts = [
        str(err.get("short_error") or ""),
        str(err.get("user_error_message") or ""),
        str(err.get("model_error_message") or ""),
        str(transcript_error or ""),
    ]
    text = "\n".join(part for part in text_parts if part)

    if step_status != STEP_STATUS_CANCELED and re.search(r"\b(?:user\s+)?(?:canceled|cancelled)\b", text, re.I) and code is None and not info["is_quota"]:
        return {"status": "interrupted", "category": None, "reset_at": None,
                "retry_after": None, "model": info["model"], "benign": True}

    category = core_failures.UNKNOWN
    if info["is_quota"] or _QUOTA_PATTERNS.search(text):
        category = core_failures.USAGE_LIMIT
    elif code == 429:
        category = "rate_limit_transient"
    elif code == 408:
        category = "timeout"
    elif code is not None and 500 <= code <= 599:
        category = "server_5xx"
    elif code in (401, 403):
        category = "terminal_auth"
    elif code is not None and 400 <= code <= 499:
        category = "terminal_invalid"
    elif _RATE_LIMIT_PATTERNS.search(text):
        category = "rate_limit_transient"
    elif _TIMEOUT_PATTERNS.search(text):
        category = "timeout"
    elif _SERVER_5XX_PATTERNS.search(text):
        category = "server_5xx"
    elif _STREAM_PATTERNS.search(text):
        category = "stream_interrupted"
    elif _NETWORK_PATTERNS.search(text):
        category = "network_transient"
    elif _AUTH_PATTERNS.search(text):
        category = "terminal_auth"
    elif _INVALID_PATTERNS.search(text):
        category = "terminal_invalid"

    return {
        "status": "failed",
        "category": category,
        "reset_at": info["reset_at"] if category == core_failures.USAGE_LIMIT else None,
        "retry_after": info["retry_after"] if category != core_failures.USAGE_LIMIT else None,
        "model": info["model"],
        "benign": False,
    }


def synthetic_error_json(category: str | None, *, retry_after: int | None = None) -> str | None:
    """Build a sanitized ``error_json`` payload understood by ``codex.detect``.

    Never carries any user prompt or raw error text.
    """
    if not category:
        return None
    if category == core_failures.USAGE_LIMIT:
        return json.dumps({"codexErrorInfo": "usageLimitExceeded"}, allow_nan=False)
    if category == "rate_limit_transient":
        if type(retry_after) is int and 0 < retry_after <= core_failures.MAX_RETRY_AFTER:
            return json.dumps({"codexErrorInfo": {"type": "rateLimitExceeded", "retryAfterSeconds": retry_after}}, allow_nan=False)
        return json.dumps({"codexErrorInfo": "rateLimitExceeded"}, allow_nan=False)
    if category == "server_5xx":
        return json.dumps({"codexErrorInfo": "serverOverloaded"}, allow_nan=False)
    if category == "timeout":
        return json.dumps({"codexErrorInfo": {"httpStatusCode": 408}}, allow_nan=False)
    if category == "network_transient":
        return json.dumps({"codexErrorInfo": "httpConnectionFailed"}, allow_nan=False)
    if category == "stream_interrupted":
        return json.dumps({"codexErrorInfo": "responseStreamDisconnected"}, allow_nan=False)
    if category == "terminal_auth":
        return json.dumps({"codexErrorInfo": "unauthorized"}, allow_nan=False)
    if category == "terminal_invalid":
        return json.dumps({"codexErrorInfo": "badRequest"}, allow_nan=False)
    if category == "terminal_policy":
        return json.dumps({"codexErrorInfo": "cyberPolicy"}, allow_nan=False)
    if category == "terminal_failure":
        return json.dumps({"codexErrorInfo": "responseTooManyFailedAttempts"}, allow_nan=False)
    return json.dumps({"codexErrorInfo": "antigravityUnknownError"}, allow_nan=False)
