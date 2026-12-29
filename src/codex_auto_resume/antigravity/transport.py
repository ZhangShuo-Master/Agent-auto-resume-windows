"""Antigravity guarded Backend adapter for Engine scheduling, pairing, and submission."""
from __future__ import annotations

from contextlib import nullcontext
import os
from pathlib import Path
import re

from ..domain import ids
from ..win import kernel as win_kernel
from . import cli_delivery, loopback, pairing, paths, usage as ag_usage

_PROMPT_MARKER_RE = re.compile(re.escape(ids.MARKER_PREFIX) + r"[0-9a-f]{16,64}\]")
_BUSY_TRAJECTORY_STATUSES = frozenset({
    "CASCADE_RUN_STATUS_RUNNING",
    "CASCADE_RUN_STATUS_BUSY",
    "CASCADE_RUN_STATUS_CANCELING",
})


def _extract_prompt_marker(prompt: str) -> str | None:
    for match in _PROMPT_MARKER_RE.finditer(prompt):
        cand = match.group(0)
        if ids.is_marker(cand):
            return cand
    return None


class AntigravityBackend:
    """Engine-compatible backend for one Antigravity Desktop or CLI home."""

    def __init__(self, home: str | Path, *, source=None, agy_exe: str | Path | None = None,
                 proc_id=None, tcp_owner=None, rpc_call=None, usage_runner=None, cli_runner=None,
                 file_holders=None, extra_prefixes: tuple[str, ...] = ()):
        self.home = Path(home)
        self.source = source
        self._explicit_agy_exe = agy_exe is not None
        self.agy_exe = Path(agy_exe) if agy_exe else paths.discover_agy_exe()
        self.kind = paths.home_kind(self.home)
        self._proc_id = proc_id
        self._tcp_owner = tcp_owner
        self._rpc_call = rpc_call
        self._usage_runner = usage_runner
        self._cli_runner = cli_runner
        self._file_holders = file_holders
        self._cli_procs: dict[str, object] = {}
        self._extra_prefixes = tuple(extra_prefixes)
        self._last_checks: dict | None = None
        self.app_look: str | None = None
        self.served_elsewhere = frozenset()

    def _reap_cli_procs(self) -> None:
        for thread_id, proc in list(self._cli_procs.items()):
            try:
                if proc is None or proc.poll() is not None:
                    self._cli_procs.pop(thread_id, None)
            except Exception:
                self._cli_procs.pop(thread_id, None)

    def _has_active_cli_proc(self, thread_id: str) -> bool:
        self._reap_cli_procs()
        return thread_id in self._cli_procs

    def _cli_home_matches_default(self) -> bool:
        runner = self._cli_runner or cli_delivery.launch_cli_resume
        if runner is not cli_delivery.launch_cli_resume or self._extra_prefixes:
            return True
        profile = (os.environ.get("USERPROFILE") or "").strip()
        base = Path(profile) if profile else Path.home()
        default_cli = base / ".gemini" / paths.ANTIGRAVITY_CLI_SUBDIR
        return paths._norm_resolved(self.home) == paths._norm_resolved(default_cli)

    def _cli_ready(self) -> bool:
        if self.kind != "cli" or not self.agy_exe:
            return False
        exe = Path(self.agy_exe)
        if not exe.is_file() or exe.name.lower() != "agy.exe":
            return False
        if not (self._explicit_agy_exe
                or paths.official_server_binary(str(exe), extra_prefixes=self._extra_prefixes)):
            return False
        return self._cli_home_matches_default()

    def _pair(self) -> dict | None:
        return pairing.pair_home(
            self.home,
            proc_id=self._proc_id,
            tcp_owner=self._tcp_owner,
            rpc_call=self._rpc_call,
            extra_prefixes=self._extra_prefixes,
        )

    def _call_rpc(self, paired: dict, rpc_path: str, payload: dict, *, timeout: float) -> dict:
        kwargs = {"timeout": timeout}
        if paired.get("scheme") == "https":
            kwargs["scheme"] = "https"
        rpc_call = self._rpc_call or loopback.request_rpc
        return rpc_call(paired["port"], paired["csrf_token"], rpc_path, payload, **kwargs)

    def _trajectories(self, paired: dict) -> dict | None:
        try:
            resp = self._call_rpc(paired, loopback.RPC_GET_TRAJECTORIES, {}, timeout=3.0)
        except Exception:
            return None
        summaries = resp.get("trajectorySummaries")
        return summaries if isinstance(summaries, dict) else None

    def _verify_target(self, paired: dict, thread_id: str) -> str | None:
        if not pairing.verify_paired(
            paired, proc_id=self._proc_id, tcp_owner=self._tcp_owner, extra_prefixes=self._extra_prefixes
        ):
            return "port_owner_changed"
        lock_state = pairing.presence_holder(
            self.home, thread_id, paired_pid=paired["pid"], proc_id=self._proc_id,
            file_holders=self._file_holders,
        )
        if lock_state not in ("none", "paired"):
            return "session_held_elsewhere"
        return None

    def engine_checks(self) -> dict:
        home_ok = "PASS" if self.home.is_dir() else "FAIL"
        cli_ok = "PASS" if (self.agy_exe and Path(self.agy_exe).is_file()) else "UNAVAILABLE"
        checks = {
            "official_location": home_ok,
            "version_runs": "PASS" if (home_ok == "PASS" and (self.kind == "desktop" or cli_ok == "PASS" or self._pair() is not None)) else "PASS" if home_ok == "PASS" else "FAIL",
            "queue_flags": "PASS" if home_ok == "PASS" else "FAIL",
            "version": f"antigravity-{self.kind}",
            "signature": ("antigravity", self.kind, str(self.agy_exe or "")),
        }
        self._last_checks = checks
        return checks

    def last_checks(self) -> dict | None:
        return self._last_checks

    def app_identity(self) -> dict | None:
        paired = self._pair()
        if paired is not None:
            self.app_look = "matched"
            return {
                "provider": "antigravity",
                "kind": self.kind,
                "pid": paired["pid"],
                "created": paired["created"],
                "port": paired["port"],
            }
        if self._cli_ready():
            self.app_look = "matched"
            return {
                "provider": "antigravity",
                "kind": "cli",
                "mode": "cli",
                "exe": str(self.agy_exe),
            }
        self.app_look = "closed"
        return None

    def loaded(self, thread_id: str, app_identity) -> str:
        if not app_identity or not ids.is_uuid(thread_id):
            return "unknown"
        if app_identity.get("mode") == "cli":
            if self._pair() is not None:
                return "unknown"
            if not self._cli_ready() or app_identity.get("exe") != str(self.agy_exe):
                return "unknown"
            lock_state = pairing.presence_holder(
                self.home, thread_id, paired_pid=None, proc_id=self._proc_id,
                file_holders=self._file_holders,
            )
            if lock_state == "unknown":
                return "unknown"
            if lock_state == "foreign":
                return "elsewhere"
            if not (self.home / "conversations" / f"{thread_id}.db").is_file():
                return "notLoaded"
            if self._has_active_cli_proc(thread_id):
                return "elsewhere"
            if self.source is not None:
                try:
                    turns, queued, _h, _m, _tm = self.source._load_steps_and_turns(thread_id)
                except Exception:
                    return "unknown"
                if turns and turns[-1].get("status") == "inProgress":
                    return "elsewhere"
                if queued:
                    return "elsewhere"
            return "loaded"
        paired = self._pair()
        if paired is None:
            return "unknown"
        if (paired["pid"], paired["created"], paired["port"]) != (
            app_identity.get("pid"), app_identity.get("created"), app_identity.get("port")
        ):
            return "unknown"
        lock_state = pairing.presence_holder(
            self.home, thread_id, paired_pid=paired["pid"], proc_id=self._proc_id,
            file_holders=self._file_holders,
        )
        if lock_state == "unknown":
            return "unknown"
        if lock_state == "foreign":
            return "elsewhere"
        if not (self.home / "conversations" / f"{thread_id}.db").is_file():
            return "notLoaded"
        summaries = self._trajectories(paired)
        if summaries is None:
            return "unknown"
        entry = summaries.get(thread_id)
        if entry is None:
            return "notLoaded"
        status = str(entry.get("status") or "")
        not_idle = bool(entry.get("notFullyIdle") or entry.get("not_fully_idle"))
        if status == "CASCADE_RUN_STATUS_IDLE" and not not_idle:
            return "loaded"
        if status in _BUSY_TRAJECTORY_STATUSES or not_idle:
            if self.source is not None and self.source.has_any_our_queued(thread_id):
                return "loaded"
            return "elsewhere"
        return "unknown"

    def holder(self, thread_id: str) -> str:
        paired = self._pair()
        pid = paired["pid"] if paired else None
        lock_state = pairing.presence_holder(
            self.home, thread_id, paired_pid=pid, proc_id=self._proc_id,
            file_holders=self._file_holders,
        )
        if lock_state == "paired":
            return "ours"
        if lock_state == "foreign":
            return "session"
        if lock_state == "none":
            return "none"
        return "unknown"

    def usage(self, *, pool: str | None = None) -> dict:
        paired = self._pair()
        if paired is not None:
            try:
                raw = self._call_rpc(paired, loopback.RPC_RETRIEVE_QUOTA, {}, timeout=4.0)
                parsed = ag_usage.parse_usage(raw, pool=pool)
                if parsed.get("available") is not None:
                    return parsed
            except Exception:
                pass
        if self.agy_exe and Path(self.agy_exe).is_file():
            try:
                usage_runner = self._usage_runner or ag_usage.run_agy_usage
                raw = usage_runner(Path(self.agy_exe), timeout=8.0)
                return ag_usage.parse_usage(raw, pool=pool)
            except Exception:
                pass
        return {
            "available": None,
            "reset_at": None,
            "limit_type": "unknown",
            "reason": "usage_unknown",
            "windows": [],
        }

    def usage_for_thread(self, reading: dict, thread_id: str) -> dict:
        """Scope a cached usage reading to the quota pool used by ``thread_id``."""
        if self.source is None or not isinstance(reading, dict):
            return reading
        pool = self.source.latest_model_pool(thread_id)
        return ag_usage.scope_reading(reading, pool) if pool is not None else reading

    def _send_via_cli(self, thread_id: str, prompt: str, *, launch_guard=None) -> dict:
        if self._has_active_cli_proc(thread_id):
            return {"outcome": "not_started", "error_code": "cli_turn_in_flight"}
        if pairing.presence_holder(self.home, thread_id, paired_pid=None, proc_id=self._proc_id,
                                   file_holders=self._file_holders) != "none":
            return {"outcome": "not_started", "error_code": "session_held_elsewhere"}
        if not (self.home / "conversations" / f"{thread_id}.db").is_file():
            return {"outcome": "not_started", "error_code": "conversation_not_found"}
        if self.source is not None:
            try:
                turns, queued, _h, _m, _tm = self.source._load_steps_and_turns(thread_id)
                if queued:
                    return {"outcome": "not_started", "error_code": "foreign_input_queued"}
                if turns and turns[-1].get("status") == "inProgress":
                    return {"outcome": "not_started", "error_code": "trajectory_not_idle"}
            except Exception:
                return {"outcome": "not_started", "error_code": "source_unreadable"}

        guard = launch_guard if launch_guard is not None else nullcontext(True)
        try:
            with guard as permitted:
                if not permitted:
                    return {"outcome": "not_started", "error_code": "queue_consent_refused"}
                if pairing.presence_holder(self.home, thread_id, paired_pid=None, proc_id=self._proc_id,
                                   file_holders=self._file_holders) != "none":
                    return {"outcome": "not_started", "error_code": "session_held_elsewhere"}
                cli_runner = self._cli_runner or cli_delivery.launch_cli_resume
                proc = cli_runner(Path(self.agy_exe), thread_id, prompt)
        except (OSError, ValueError):
            return {"outcome": "not_started", "error_code": "cli_launch_failed"}
        except Exception:
            return {"outcome": "unknown", "error_code": "queue_response_unconfirmed",
                    "receipt_detail": "unrecognized_stdout"}
        self._cli_procs[thread_id] = proc
        return {"outcome": "accepted", "queue_id": None}

    def send(self, thread_id: str, prompt: str, *, launch_guard=None, client_id=None) -> dict:
        if not ids.is_uuid(thread_id) or not isinstance(prompt, str) or not prompt:
            return {"outcome": "not_started", "error_code": "invalid_request"}

        paired = self._pair()
        if paired is None:
            if self._cli_ready():
                return self._send_via_cli(thread_id, prompt, launch_guard=launch_guard)
            return {"outcome": "not_started", "error_code": "app_not_paired"}
        err = self._verify_target(paired, thread_id)
        if err is not None:
            return {"outcome": "not_started", "error_code": err}

        summaries = self._trajectories(paired)
        if not isinstance(summaries, dict):
            return {"outcome": "not_started", "error_code": "trajectory_unreadable"}
        entry = summaries.get(thread_id)
        if not isinstance(entry, dict) or str(entry.get("status") or "") != "CASCADE_RUN_STATUS_IDLE":
            return {"outcome": "not_started", "error_code": "trajectory_not_idle"}
        if entry.get("notFullyIdle") or entry.get("not_fully_idle"):
            return {"outcome": "not_started", "error_code": "trajectory_not_idle"}

        if self.source is not None:
            try:
                # Re-check queued state immediately before transmission
                _t, queued, _h, _m, _tm = self.source._load_steps_and_turns(thread_id)
                if queued:
                    return {"outcome": "not_started", "error_code": "foreign_input_queued"}
            except Exception:
                return {"outcome": "not_started", "error_code": "source_unreadable"}

        payload = {
            "cascadeId": thread_id,
            "items": [{"text": prompt}],
            "deliveryStrategy": "MESSAGE_DELIVERY_STRATEGY_UNSPECIFIED",
            "continueExecution": True,
        }
        guard = launch_guard if launch_guard is not None else nullcontext(True)
        conn = None
        if (self._rpc_call or loopback.request_rpc) is loopback.request_rpc:
            try:
                # Open the loopback socket before taking the SQLite consent write transaction (P2 #2).
                conn = loopback.connect_rpc(
                    paired["port"], scheme=paired.get("scheme", "http"), timeout=6.0
                )
            except loopback.LoopbackError:
                return {"outcome": "not_started", "error_code": "connect_refused_before_send"}
            except Exception:
                return {"outcome": "not_started", "error_code": "connect_refused_before_send"}

            err = self._verify_target(paired, thread_id)
            if err is not None:
                conn.close()
                return {"outcome": "not_started", "error_code": err}

            try:
                with guard as permitted:
                    if not permitted:
                        conn.close()
                        return {"outcome": "not_started", "error_code": "queue_consent_refused"}
                    err = self._verify_target(paired, thread_id)
                    if err is not None:
                        conn.close()
                        return {"outcome": "not_started", "error_code": err}
                    loopback.write_rpc(conn, paired["csrf_token"], loopback.RPC_SEND_USER_MESSAGE, payload)
            except loopback.LoopbackError as exc:
                try:
                    conn.close()
                except Exception:
                    pass
                if exc.before_send:
                    return {"outcome": "not_started", "error_code": "connect_refused_before_send"}
                return {"outcome": "unknown", "error_code": "queue_response_unconfirmed",
                        "receipt_detail": "unrecognized_stdout"}
            except Exception:
                try:
                    conn.close()
                except Exception:
                    pass
                return {"outcome": "unknown", "error_code": "queue_response_unconfirmed",
                        "receipt_detail": "unrecognized_stdout"}
            try:
                loopback.finish_rpc(conn)
            except loopback.LoopbackError:
                return {"outcome": "unknown", "error_code": "queue_response_unconfirmed",
                        "receipt_detail": "unrecognized_stdout"}
            except Exception:
                return {"outcome": "unknown", "error_code": "queue_response_unconfirmed",
                        "receipt_detail": "unrecognized_stdout"}
        else:
            err = self._verify_target(paired, thread_id)
            if err is not None:
                return {"outcome": "not_started", "error_code": err}
            try:
                with guard as permitted:
                    if not permitted:
                        return {"outcome": "not_started", "error_code": "queue_consent_refused"}
                    err = self._verify_target(paired, thread_id)
                    if err is not None:
                        return {"outcome": "not_started", "error_code": err}
                    self._call_rpc(paired, loopback.RPC_SEND_USER_MESSAGE, payload, timeout=6.0)
            except loopback.LoopbackError as exc:
                if exc.before_send:
                    return {"outcome": "not_started", "error_code": "connect_refused_before_send"}
                return {"outcome": "unknown", "error_code": "queue_response_unconfirmed",
                        "receipt_detail": "unrecognized_stdout"}
            except Exception:
                return {"outcome": "unknown", "error_code": "queue_response_unconfirmed",
                        "receipt_detail": "unrecognized_stdout"}

        queue_id = None
        marker = _extract_prompt_marker(prompt)
        if self.source is not None and marker is not None:
            try:
                rows = self.source.queued_rows(thread_id, marker)
                if rows:
                    queue_id = rows[-1]["id"]
            except Exception:
                pass
        return {"outcome": "accepted", "queue_id": queue_id}

    def delete_queue(self, thread_id: str, queue_id: str) -> bool:
        if not ids.is_uuid(thread_id) or not ids.is_uuid(queue_id) or self.source is None:
            return False
        paired = self._pair()
        if paired is None:
            return False
        if self._verify_target(paired, thread_id) is not None:
            return False
        step_idx = self.source.queued_step_index(thread_id, queue_id, require_our_marker=True)
        if step_idx is None:
            return False

        payload = {"cascadeId": thread_id, "stepIndex": step_idx}
        if (self._rpc_call or loopback.request_rpc) is loopback.request_rpc:
            try:
                conn = loopback.connect_rpc(
                    paired["port"], scheme=paired.get("scheme", "http"), timeout=4.0
                )
            except Exception:
                return False
            try:
                if self._verify_target(paired, thread_id) is not None:
                    conn.close()
                    return False
                if self.source.queued_step_index(thread_id, queue_id, require_our_marker=True) != step_idx:
                    conn.close()
                    return False
                loopback.write_rpc(conn, paired["csrf_token"], loopback.RPC_DELETE_QUEUED_STEP, payload)
                resp = loopback.finish_rpc(conn)
            except Exception:
                try:
                    conn.close()
                except Exception:
                    pass
                return False
        else:
            if self._verify_target(paired, thread_id) is not None:
                return False
            if self.source.queued_step_index(thread_id, queue_id, require_our_marker=True) != step_idx:
                return False
            try:
                resp = self._call_rpc(paired, loopback.RPC_DELETE_QUEUED_STEP, payload, timeout=4.0)
            except Exception:
                return False

        if not isinstance(resp, dict) or resp.get("success") is False or "error" in resp or "code" in resp:
            return False
        if resp.get("success") is True:
            return True
        return self.source.queued_step_index(thread_id, queue_id, require_our_marker=False) is None


Backend = AntigravityBackend
