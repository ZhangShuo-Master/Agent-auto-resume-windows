"""Antigravity status, watched-homes view, and capability compatibility evaluation."""
from __future__ import annotations

import os
from pathlib import Path
import re
import subprocess
import time

from .. import antigravity_homes
from ..domain.vocabulary import HomeState
from ..win.kernel import NO_WINDOW
from ..windows import AdapterError, HomeLock
from . import pairing
from .paths import discover_agy_exe, discover_homes

CAPABILITIES = (
    "ag_home_history",
    "ag_protobuf_steps",
    "ag_projection_freshness",
    "ag_usage_limit_detection",
    "ag_usage_probe",
    "ag_server_pairing",
    "ag_loaded_state_detection",
    "ag_exact_delivery_withdraw",
)

_VERSION_RE = re.compile(r"(\d+\.\d+\.\d+(?:[-+._A-Za-z0-9]*)?)")


def _probe_cli_version(agy_exe: Path | None) -> str | None:
    """Run windowless `agy --version` only on an explicit live check."""
    if agy_exe is None:
        return None
    try:
        completed = subprocess.run(
            [str(agy_exe), "--version"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=5.0,
            stdin=subprocess.DEVNULL,
            creationflags=NO_WINDOW,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    output = ((completed.stdout or "") + "\n" + (completed.stderr or "")).strip()
    if not output:
        return None
    match = _VERSION_RE.search(output)
    if match:
        return match.group(1)[:48]
    first = output.splitlines()[0].strip()
    return first[:48] if first else None


def _home_state(path: Path, *, enabled: bool, watcher_running: bool | None, is_custom: bool) -> str:
    if not enabled:
        return "disabled"
    if is_custom:
        if antigravity_homes.problem(path) is not None:
            return HomeState.UNAVAILABLE.value
    elif not path.is_dir():
        return HomeState.UNAVAILABLE.value
    try:
        with HomeLock(path):
            return "waiting" if watcher_running is not True else HomeState.WATCHED.value
    except AdapterError as exc:
        if str(exc) == "home_lock_busy":
            return HomeState.WATCHED.value if watcher_running is True else HomeState.LOCK_BUSY.value
        return HomeState.UNAVAILABLE.value
    except OSError:
        return HomeState.UNAVAILABLE.value


def _cap(state: str, tier: str, source: str, reason: str) -> dict:
    return {"state": state, "tier": tier, "source": source, "reason": reason}


def status_view(settings: dict | None, *, live: bool = False, watcher_running: bool | None = None,
                now: float | None = None, env=None, explicit_root=None,
                codex_home_overridden: bool = False) -> dict:
    """Build the Dashboard's Antigravity status, homes list, and compatibility capability map."""
    cfg = settings if isinstance(settings, dict) else {}
    checked_at = float(time.time() if now is None else now)
    enabled = bool(cfg.get("antigravity_enabled", True))
    codex_enabled = bool(cfg.get("codex_enabled", True))
    auto_discover = bool(cfg.get(antigravity_homes.AUTO_DISCOVER, True))
    source_word = "live" if live else "local"

    agy_exe = discover_agy_exe(cfg.get("agy_exe"), env=env)
    cli_found = agy_exe is not None
    cli_version = _probe_cli_version(agy_exe) if (live and cli_found) else None

    homes_list: list[dict] = []
    seen_keys: set[str] = set()
    readable_homes: list[Path] = []

    if auto_discover:
        for path, alias in discover_homes(env=env, explicit_root=explicit_root,
                                          codex_home_overridden=codex_home_overridden):
            try:
                resolved_key = antigravity_homes.key(path)
            except (OSError, ValueError, RuntimeError):
                continue
            seen_keys.add(resolved_key)
            state = _home_state(path, enabled=enabled, watcher_running=watcher_running, is_custom=False)
            if state not in (HomeState.UNAVAILABLE.value, "disabled"):
                readable_homes.append(path)
            elif not enabled and path.is_dir():
                readable_homes.append(path)
            homes_list.append({"key": "", "alias": alias, "path": str(path), "state": state})

    for entry in antigravity_homes.coerce(cfg.get(antigravity_homes.FIELD, []), []):
        raw_path = entry["path"]
        alias = entry["alias"]
        path = Path(raw_path)
        try:
            custom_key = antigravity_homes.key(path)
        except (OSError, ValueError, RuntimeError):
            custom_key = None
        if custom_key is not None and custom_key in seen_keys:
            state = HomeState.DUPLICATE.value
        else:
            if custom_key is not None:
                seen_keys.add(custom_key)
            state = _home_state(path, enabled=enabled, watcher_running=watcher_running, is_custom=True)
            if state not in (HomeState.UNAVAILABLE.value, HomeState.DUPLICATE.value, "disabled"):
                readable_homes.append(path)
            elif not enabled and antigravity_homes.problem(path) is None:
                readable_homes.append(path)
        homes_list.append({"key": custom_key, "alias": alias, "path": raw_path, "state": state})

    paired_count = 0
    if enabled:
        for home in readable_homes:
            try:
                if pairing.pair_home(home) is not None:
                    paired_count += 1
            except (AdapterError, OSError):
                continue

    has_home = len(readable_homes) > 0
    has_delivery = paired_count > 0 or cli_found
    if not enabled:
        server_state = "disabled"
    elif not has_home:
        server_state = "no_home"
    elif paired_count > 0:
        server_state = "matched"
    elif cli_found:
        server_state = "offline_cli"
    else:
        server_state = "offline_none"

    ready_word = "CHECKED" if live else "COMPATIBLE"
    home_cap = ready_word if has_home else "UNKNOWN"
    delivery_cap = ready_word if (has_home and has_delivery) else ("COMPATIBLE" if cli_found else "UNKNOWN")
    pairing_cap = ("CHECKED" if paired_count > 0 else (ready_word if has_home else "UNKNOWN"))
    probe_cap = ("CHECKED" if paired_count > 0 else (ready_word if (has_home and cli_found) else ("COMPATIBLE" if has_home else "UNKNOWN")))

    capabilities = {
        "ag_home_history": _cap(home_cap, "required", source_word,
                                "home_found" if has_home else "no_home"),
        "ag_protobuf_steps": _cap(home_cap, "required", source_word,
                                  "schema_supported" if has_home else "no_home"),
        "ag_projection_freshness": _cap(home_cap, "required", source_word,
                                        "db_mtime_and_steps" if has_home else "no_home"),
        "ag_usage_limit_detection": _cap(home_cap, "required", source_word,
                                         "trajectory_errors" if has_home else "no_home"),
        "ag_usage_probe": _cap(probe_cap, "optional", source_word,
                               "rpc_live" if paired_count > 0 else ("cli_usage" if cli_found else "rpc_when_open")),
        "ag_server_pairing": _cap(pairing_cap, "optional", source_word,
                                  "server_paired" if paired_count > 0 else "daemon_discovery"),
        "ag_loaded_state_detection": _cap(home_cap, "required", source_word,
                                          "step_and_rpc" if has_home else "no_home"),
        "ag_exact_delivery_withdraw": _cap(delivery_cap, "required", source_word,
                                           "rpc_or_cli" if has_delivery else "no_delivery_route"),
    }

    if not enabled:
        engine_state = "disabled"
        overall = "CHECKED" if (has_home and live) else ("COMPATIBLE" if has_home else "UNKNOWN")
    elif has_home and has_delivery:
        engine_state = "checked" if live else "compatible"
        overall = "CHECKED" if live else "COMPATIBLE"
    elif has_home and not has_delivery:
        # Desktop-only installation with IDE currently closed and no standalone agy CLI installed:
        # compatible as soon as the IDE opens its local LanguageServer.
        engine_state = "compatible"
        overall = "COMPATIBLE"
    elif cli_found:
        engine_state = "checked" if live else "compatible"
        overall = "CHECKED" if live else "COMPATIBLE"
    else:
        engine_state = "unavailable"
        overall = "UNKNOWN"

    return {
        "status": "ok",
        "enabled": enabled,
        "codex_enabled": codex_enabled,
        "auto_discover": auto_discover,
        "live": bool(live),
        "checked_at": checked_at,
        "engine_state": engine_state,
        "overall": overall,
        "cli_found": cli_found,
        "cli_version": cli_version,
        "server_state": server_state,
        "homes": homes_list,
        "capabilities": capabilities,
    }
