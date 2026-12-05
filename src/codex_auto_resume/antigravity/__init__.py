"""Read-only observation and guarded loopback resume adapter for Google Antigravity."""
from __future__ import annotations

from .history import HistoryNotYet, LocalSource
from .paths import (ANTIGRAVITY_CLI_SUBDIR, ANTIGRAVITY_DESKTOP_SUBDIR, ENV_AGY_EXE,
                    ENV_ANTIGRAVITY_ROOT, discover_agy_exe, discover_homes, home_kind)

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


def __getattr__(name: str):
    if name in ("CAPABILITIES", "status_view"):
        from . import compat
        return getattr(compat, name)
    if name in ("AntigravityBackend", "Backend"):
        from .transport import AntigravityBackend
        return AntigravityBackend
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
