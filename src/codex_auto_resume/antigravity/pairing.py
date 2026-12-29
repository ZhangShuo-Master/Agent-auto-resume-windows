"""Live Antigravity language_server pairing and session lock verification."""
from __future__ import annotations

import json
import os
from pathlib import Path

from ..domain.errors import AdapterError
from ..domain import ids
from ..win import inventory as win_inventory, kernel as win_kernel
from . import loopback
from .paths import official_server_binary

MAX_HUB_BYTES = 65536
MAX_LOCK_BYTES = 16384


def _read_json_file(path: Path, max_bytes: int) -> dict | None:
    try:
        raw = path.read_bytes()
    except OSError:
        return None
    if not raw or len(raw) > max_bytes:
        return None
    try:
        parsed = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        return None
    return parsed if isinstance(parsed, dict) else None


def _hub_fields(data: dict) -> tuple[int, int, str, str] | None:
    pid = data.get("pid")
    scheme = "http"
    if "httpPort" in data and data.get("httpPort") is not None:
        port = data.get("httpPort")
    elif "http_port" in data and data.get("http_port") is not None:
        port = data.get("http_port")
    elif "httpsPort" in data and data.get("httpsPort") is not None:
        port = data.get("httpsPort")
        scheme = "https"
    elif "https_port" in data and data.get("https_port") is not None:
        port = data.get("https_port")
        scheme = "https"
    else:
        port = data.get("port")
        if data.get("https") is True or str(data.get("protocol") or "").lower() == "https":
            scheme = "https"
    token = data.get("csrfToken") if "csrfToken" in data else data.get("csrf_token")
    if type(pid) is not int or pid <= 0:
        return None
    if type(port) is not int or not 1 <= port <= 65535:
        return None
    if not isinstance(token, str) or not token.strip():
        return None
    return pid, port, token, scheme


def verify_paired(paired: dict, *, proc_id=None, tcp_owner=None,
                  extra_prefixes: tuple[str, ...] = ()) -> bool:
    """Re-verify live listener PID ownership, process creation time, and binary path."""
    if not isinstance(paired, dict):
        return False
    if proc_id is None:
        proc_id = win_kernel.process_identity
    if tcp_owner is None:
        tcp_owner = win_kernel.tcp_listener_pid
    pid = paired.get("pid")
    port = paired.get("port")
    created = paired.get("created")
    if type(pid) is not int or type(port) is not int or type(created) is not int:
        return False
    try:
        if tcp_owner(port) != pid:
            return False
        proc = proc_id(pid)
    except (AdapterError, OSError):
        return False
    if not isinstance(proc, dict) or proc.get("created") != created:
        return False
    return official_server_binary(proc.get("path"), extra_prefixes=extra_prefixes)


def pair_home(home: str | Path, *, proc_id=None,
              tcp_owner=None, rpc_call=None,
              extra_prefixes: tuple[str, ...] = ()) -> dict | None:
    """Identify the single verified live ``language_server`` serving ``home``.

    Binds ``hub_*.json`` metadata to:
    1. Live process identity and creation time via ``proc_id``
    2. Trusted binary path via ``official_server_binary``
    3. Loopback TCP listener PID ownership via ``tcp_owner``
    4. Authenticated loopback ``GetStatus`` response via ``rpc_call``
    5. Post-handshake re-verification that listener owner and creation time did not drift

    Returns ``None`` on absent, stale, conflicting (> 1), or unreadable hubs.
    """
    if proc_id is None:
        proc_id = win_kernel.process_identity
    if tcp_owner is None:
        tcp_owner = win_kernel.tcp_listener_pid
    if rpc_call is None:
        rpc_call = loopback.request_rpc
    daemon_dir = Path(home) / "daemon"
    try:
        if not daemon_dir.is_dir():
            return None
        candidates = sorted(daemon_dir.glob("hub_*.json"))
    except OSError:
        return None
    if not candidates:
        return None

    verified: list[dict] = []
    seen_ports: set[tuple[int, int]] = set()
    for hub_file in candidates:
        data = _read_json_file(hub_file, MAX_HUB_BYTES)
        if data is None:
            continue
        parsed = _hub_fields(data)
        if parsed is None:
            continue
        pid, port, token, scheme = parsed
        try:
            proc = proc_id(pid)
        except (AdapterError, OSError):
            continue
        if not isinstance(proc, dict) or type(proc.get("created")) is not int:
            continue
        if not official_server_binary(proc.get("path"), extra_prefixes=extra_prefixes):
            continue
        if tcp_owner(port) != pid:
            continue
        try:
            kwargs = {"timeout": 2.0}
            if scheme == "https":
                kwargs["scheme"] = "https"
            status = rpc_call(port, token, loopback.RPC_GET_STATUS, {}, **kwargs)
        except Exception:
            continue
        if not isinstance(status, dict) or "error" in status or "code" in status:
            continue
        # Post-RPC re-verification ensures the listener and process did not rotate mid-handshake.
        candidate = {
            "pid": pid,
            "created": proc["created"],
            "path": proc.get("path"),
            "port": port,
            "csrf_token": token,
            "scheme": scheme,
        }
        if not verify_paired(candidate, proc_id=proc_id, tcp_owner=tcp_owner, extra_prefixes=extra_prefixes):
            continue
        if (pid, port) in seen_ports:
            continue
        seen_ports.add((pid, port))
        verified.append(candidate)

    if len(verified) != 1:
        return None
    return verified[0]


def _os_lock_holder(lock_path: Path, *, paired_pid: int | None, allow_empty_unlocked: bool,
                    file_holders=None) -> str:
    """Resolve an OS-held or 0-byte ``presence/<uuid>.lock`` file via Restart Manager."""
    if file_holders is None:
        file_holders = win_inventory.resource_users
    try:
        raw_holders = file_holders(lock_path)
    except (AdapterError, OSError):
        return "unknown"
    if not isinstance(raw_holders, (list, tuple)):
        return "unknown"
    own = os.getpid()
    holders = [h for h in raw_holders if isinstance(h, dict) and h.get("pid") != own]
    if not holders:
        return "none" if allow_empty_unlocked else "unknown"
    pids: list[int] = []
    for holder in holders:
        pid = holder.get("pid")
        if type(pid) is not int or pid <= 0:
            return "unknown"
        pids.append(pid)
    if paired_pid is not None and all(pid == paired_pid for pid in pids):
        return "paired"
    return "foreign"


def presence_holder(home: str | Path, thread_id: str, *, paired_pid: int | None = None,
                    proc_id=None, file_holders=None) -> str:
    """Inspect ``presence/<thread_id>.lock`` and return ``'none'|'paired'|'foreign'|'unknown'``.

    Antigravity 2.0 creates 0-byte ``presence/<uuid>.lock`` files and holds OS-level file
    locks on active conversations rather than writing JSON metadata. Non-empty files continue
    to be parsed as JSON lock descriptors; empty or OS-locked files are resolved fail-closed
    through Windows Restart Manager handle ownership (``win_inventory.resource_users``).
    """
    if not ids.is_uuid(thread_id):
        return "unknown"
    if proc_id is None:
        proc_id = win_kernel.process_identity
    lock_path = Path(home) / "presence" / f"{thread_id}.lock"
    try:
        exists = lock_path.exists()
    except OSError:
        return "unknown"
    if not exists:
        return "none"

    try:
        raw = lock_path.read_bytes()
    except OSError:
        return _os_lock_holder(
            lock_path, paired_pid=paired_pid, allow_empty_unlocked=False, file_holders=file_holders
        )

    if not raw:
        return _os_lock_holder(
            lock_path, paired_pid=paired_pid, allow_empty_unlocked=True, file_holders=file_holders
        )

    if len(raw) > MAX_LOCK_BYTES:
        return "unknown"
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        return "unknown"
    if not isinstance(data, dict):
        return "unknown"
    pid = data.get("pid")
    if type(pid) is not int or pid <= 0:
        return "unknown"
    try:
        proc = proc_id(pid)
    except AdapterError as exc:
        if str(exc) == "process_exited":
            return "none"
        return "unknown"
    except OSError:
        return "unknown"
    if not isinstance(proc, dict):
        return "unknown"
    recorded_created = data.get("created")
    if type(recorded_created) is int and proc.get("created") != recorded_created:
        return "none"
    if paired_pid is not None and pid == paired_pid:
        return "paired"
    return "foreign"
