"""Non-blocking windowless CLI continuation launcher for Google Antigravity CLI/ACP."""
from __future__ import annotations

import os
from pathlib import Path
import subprocess

from ..domain import ids
from ..win.kernel import NO_WINDOW


def build_cli_argv(agy_exe: Path, thread_id: str, prompt: str) -> list[str]:
    """Build exact-UUID non-interactive `agy.exe --resume=... --print=...` argv."""
    if not ids.is_uuid(thread_id):
        raise ValueError("conversation id must be a canonical UUID")
    if not isinstance(prompt, str) or not prompt:
        raise ValueError("continuation prompt must be a non-empty string")
    return [
        str(agy_exe),
        f"--resume={thread_id}",
        "--disable-slash-commands",
        "--output-format=json",
        f"--print={prompt}",
    ]


def launch_cli_resume(agy_exe: Path, thread_id: str, prompt: str, *, env=None):
    """Spawn windowless `agy.exe` to deliver one continuation turn without blocking the watcher."""
    argv = build_cli_argv(agy_exe, thread_id, prompt)
    merged_env = dict(os.environ if env is None else env)
    merged_env["ANTIGRAVITY_DISABLE_TELEMETRY"] = "1"
    return subprocess.Popen(
        argv,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        env=merged_env,
        creationflags=NO_WINDOW,
        close_fds=True,
    )
