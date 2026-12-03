"""Antigravity home directories and executable discovery on Windows."""
from __future__ import annotations

import os
from pathlib import Path
import tempfile

from .. import config

ENV_ANTIGRAVITY_ROOT = "CODEX_AR_ANTIGRAVITY_ROOT"
ENV_AGY_EXE = "CODEX_AR_AGY_EXE"

ANTIGRAVITY_DESKTOP_SUBDIR = "antigravity"
ANTIGRAVITY_CLI_SUBDIR = "antigravity-cli"

_HOME_SPECS = (
    (ANTIGRAVITY_DESKTOP_SUBDIR, "Antigravity"),
    (ANTIGRAVITY_CLI_SUBDIR, "Antigravity CLI"),
)
_OFFICIAL_SERVER_NAMES = frozenset({
    "language_server.exe",
    "language_server_windows_x64.exe",
    "agy.exe",
    "antigravity.exe",
})


def _norm_resolved(path: Path) -> str:
    try:
        return os.path.normcase(os.path.abspath(str(path.resolve())))
    except OSError:
        return os.path.normcase(os.path.abspath(str(path)))


def _is_under(child: str, parent: str) -> bool:
    if not parent:
        return False
    return child == parent or child.startswith(parent.rstrip("\\/") + os.sep)


def _isolated_codex_override(environ) -> bool:
    raw = (environ.get("CODEX_HOME") or "").strip()
    if not raw:
        return False
    target = _norm_resolved(Path(raw))
    user_home = (environ.get("USERPROFILE") or "").strip()
    if user_home and not _is_under(target, _norm_resolved(Path(user_home))):
        return True
    for temp_key in ("TEMP", "TMP"):
        temp_val = (environ.get(temp_key) or "").strip()
        if temp_val and _is_under(target, _norm_resolved(Path(temp_val))):
            return True
    if _is_under(target, _norm_resolved(Path(tempfile.gettempdir()))):
        return True
    return False


def _looks_like_home(path: Path) -> bool:
    try:
        return (path.is_dir()
                and ((path / "conversation_summaries.db").is_file()
                     or (path / "conversations").is_dir()
                     or (path / "daemon").is_dir()))
    except OSError:
        return False


def home_kind(path: Path) -> str:
    """Return 'cli' for antigravity-cli homes and 'desktop' otherwise."""
    try:
        name = Path(path).name.lower()
    except (TypeError, ValueError):
        return "desktop"
    return "cli" if "cli" in name else "desktop"


def potential_homes(*, env=None, explicit_root=None, codex_home_overridden: bool = False) -> list[tuple[Path, str]]:
    """Return candidate Antigravity home paths regardless of current directory existence."""
    environ = os.environ if env is None else env
    raw_root = explicit_root if explicit_root is not None else (environ.get(ENV_ANTIGRAVITY_ROOT) or "").strip()
    if raw_root:
        root = Path(raw_root)
        return [(root / subdir, alias) for subdir, alias in _HOME_SPECS]
    if codex_home_overridden or _isolated_codex_override(environ):
        return []
    profile = (environ.get("USERPROFILE") or "").strip()
    base = Path(profile) if profile else Path.home()
    gemini_dir = base / ".gemini"
    return [(gemini_dir / subdir, alias) for subdir, alias in _HOME_SPECS]


def discover_homes(*, env=None, explicit_root=None, codex_home_overridden: bool = False) -> list[tuple[Path, str]]:
    """Return discovered ``[(home_path, alias), ...]`` for Antigravity Desktop and CLI.

    When neither ``explicit_root`` nor ``CODEX_AR_ANTIGRAVITY_ROOT`` is provided,
    isolated test overrides (explicit ``--codex-home`` or ``CODEX_HOME`` outside
    normal user storage) suppress auto-discovery so host ``%USERPROFILE%\\.gemini``
    state cannot leak into isolated Codex test runs.
    """
    environ = os.environ if env is None else env
    raw_root = explicit_root if explicit_root is not None else (environ.get(ENV_ANTIGRAVITY_ROOT) or "").strip()
    if raw_root:
        root = Path(raw_root)
        roots = []
        for subdir, alias in _HOME_SPECS:
            candidate = root / subdir
            if candidate.is_dir():
                roots.append((candidate, alias))
        if not roots and _looks_like_home(root):
            alias = "Antigravity CLI" if home_kind(root) == "cli" else "Antigravity"
            roots.append((root, alias))
        return roots

    if codex_home_overridden or _isolated_codex_override(environ):
        return []

    profile = (environ.get("USERPROFILE") or "").strip()
    base = Path(profile) if profile else Path.home()
    gemini_dir = base / ".gemini"
    found = []
    for subdir, alias in _HOME_SPECS:
        candidate = gemini_dir / subdir
        try:
            if candidate.is_dir():
                found.append((candidate, alias))
        except OSError:
            continue
    return found


def discover_agy_exe(override: str | None = None, *, env=None) -> Path | None:
    """Resolve and validate ``agy.exe`` from override, env, or ``%LOCALAPPDATA%\\agy\\bin``."""
    environ = os.environ if env is None else env
    candidates = []
    for raw in (override, environ.get(ENV_AGY_EXE)):
        if isinstance(raw, str) and raw.strip():
            candidates.append(Path(raw.strip()))
    local_app = (environ.get("LOCALAPPDATA") or "").strip()
    if local_app:
        candidates.append(Path(local_app) / "agy" / "bin" / "agy.exe")
    for candidate in candidates:
        try:
            resolved = candidate.resolve()
            if resolved.is_file() and resolved.name.lower() == "agy.exe":
                return resolved
        except OSError:
            continue
    return None


def official_server_binary(path_str: str | None, *, extra_prefixes: tuple[str, ...] = (), env=None) -> bool:
    """Return True if ``path_str`` points to an expected Antigravity server binary location."""
    if not isinstance(path_str, str) or not path_str.strip():
        return False
    norm = os.path.normcase(os.path.abspath(path_str.strip()))
    if Path(norm).name not in _OFFICIAL_SERVER_NAMES:
        return False
    environ = os.environ if env is None else env
    allowed_roots = []
    local_app = (environ.get("LOCALAPPDATA") or "").strip()
    if local_app:
        base = Path(local_app)
        allowed_roots.append(_norm_resolved(base / "Programs" / "antigravity"))
        allowed_roots.append(_norm_resolved(base / "Programs" / "Antigravity"))
        allowed_roots.append(_norm_resolved(base / "agy"))
    for key in ("ProgramFiles", "ProgramFiles(x86)", "ProgramW6432"):
        val = (environ.get(key) or "").strip()
        if val:
            allowed_roots.append(_norm_resolved(Path(val) / "Antigravity"))
            allowed_roots.append(_norm_resolved(Path(val) / "Google" / "Antigravity"))
    for prefix in extra_prefixes:
        if prefix:
            allowed_roots.append(_norm_resolved(Path(prefix)))
    # Also accept tests when installed layout sits alongside python or custom local root if prefixed
    if not allowed_roots and config.PROJECT_ROOT:
        return False
    return any(_is_under(norm, root) for root in allowed_roots)
