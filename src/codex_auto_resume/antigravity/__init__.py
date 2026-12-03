"""Read-only observation and guarded loopback resume adapter for Google Antigravity."""
from __future__ import annotations

from .compat import CAPABILITIES, status_view
from .history import HistoryNotYet, LocalSource
from .paths import (ANTIGRAVITY_CLI_SUBDIR, ANTIGRAVITY_DESKTOP_SUBDIR, ENV_AGY_EXE,
                    ENV_ANTIGRAVITY_ROOT, discover_agy_exe, discover_homes, home_kind)
from .transport import AntigravityBackend

Backend = AntigravityBackend

__all__ = [
    "ANTIGRAVITY_CLI_SUBDIR",
    "ANTIGRAVITY_DESKTOP_SUBDIR",
    "AntigravityBackend",
    "Backend",
    "CAPABILITIES",
    "ENV_AGY_EXE",
    "ENV_ANTIGRAVITY_ROOT",
    "HistoryNotYet",
    "LocalSource",
    "discover_agy_exe",
    "discover_homes",
    "home_kind",
    "status_view",
]
