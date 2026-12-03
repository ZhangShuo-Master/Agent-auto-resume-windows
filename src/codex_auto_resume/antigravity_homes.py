"""The Antigravity homes a watcher is set to watch, as Settings keep them.

Symmetric with `homes.py` for Codex: auto-discovered default homes (`%USERPROFILE%\\.gemini\\antigravity`
and `%USERPROFILE%\\.gemini\\antigravity-cli`, governed by `antigravity_auto_discover`) plus up to
`MAX_EXTRA` additional Antigravity homes named in `antigravity_homes`, each a local folder and an
alias of 1 to 32 characters. Written only in the Dashboard (`DASHBOARD_ONLY`).
"""
from __future__ import annotations

import hashlib
import os
from pathlib import Path, PureWindowsPath
import re

FIELD = "antigravity_homes"
AUTO_DISCOVER = "antigravity_auto_discover"
MAX_EXTRA = 3
ALIAS_MAX = 32
PATH_MAX = 260

UNC, LINK, MISSING, NO_STATE = "unc", "link", "missing", "no_state"
PROBLEMS = {
    UNC: "a network path (\\\\server\\share) is not watched",
    LINK: "the folder is a link or a junction; name the folder it points to",
    MISSING: "there is no such folder",
    NO_STATE: "the folder holds no Antigravity state (conversation_summaries.db or conversations/)",
}


def as_written(path) -> str:
    """An Antigravity home's path as written, absolute and case-folded."""
    return os.path.normcase(os.path.abspath(str(path)))


def key(path) -> str:
    """SHA-256 of resolved, case-folded path (matches `homes.key` and `HomeLock`)."""
    resolved = os.path.normcase(str(Path(path).resolve()))
    return hashlib.sha256(resolved.encode("utf-8")).hexdigest()


def _text(value, low, high) -> bool:
    return (isinstance(value, str) and low <= len(value) <= high
            and not any(ord(character) < 32 or ord(character) == 127 for character in value))


def _path_ok(value) -> bool:
    if not _text(value, 3, PATH_MAX):
        return False
    pure = PureWindowsPath(value)
    return bool(pure.is_absolute() and re.fullmatch(r"[A-Za-z]:", pure.drive or ""))


def _alias_ok(value) -> bool:
    return _text(value, 1, ALIAS_MAX) and value.strip() == value and bool(value.strip())


def well_formed(value) -> bool:
    """Whether `value` is a list of at most MAX_EXTRA {'path', 'alias'} dicts with unique paths and aliases."""
    if not isinstance(value, list) or len(value) > MAX_EXTRA:
        return False
    for entry in value:
        if not isinstance(entry, dict) or set(entry) != {"path", "alias"}:
            return False
        if not _path_ok(entry["path"]) or not _alias_ok(entry["alias"]):
            return False
    paths = {os.path.normcase(os.path.normpath(entry["path"])) for entry in value}
    aliases = {entry["alias"].casefold() for entry in value}
    return len(paths) == len(aliases) == len(value)


def coerce(value, default):
    """Settings coercer: copied list when well-formed, else `default`."""
    if not well_formed(value):
        return list(default)
    return [{"path": entry["path"], "alias": entry["alias"]} for entry in value]


def problem(path) -> str | None:
    """Why `path` cannot be watched as an Antigravity home now, or None."""
    text = str(path)
    if text.startswith(("\\\\", "//")):
        return UNC
    folder = Path(text)
    try:
        if folder.is_symlink() or (hasattr(folder, "is_junction") and folder.is_junction()):
            return LINK
        if not folder.is_dir():
            return MISSING
        has_state = (
            (folder / "conversation_summaries.db").is_file()
            or (folder / "conversations").is_dir()
            or (folder / "daemon").is_dir()
        )
        if not has_state:
            return NO_STATE
    except OSError:
        return MISSING
    return None


def strict(value, default_homes, identity) -> None:
    """Validate Dashboard writes of `antigravity_homes` against local folders and defaults."""
    if not well_formed(value):
        raise ValueError(
            "invalid value for antigravity_homes: at most %d homes, each a local folder and an alias "
            "of 1 to %d characters, no two alike" % (MAX_EXTRA, ALIAS_MAX)
        )
    seen = {}
    for default_path, default_alias in (default_homes or ()):
        default_id = identity(default_path) if default_path is not None else None
        if default_id is not None:
            seen[default_id] = default_alias or "a default Antigravity home"
    for entry in value:
        found = problem(entry["path"])
        if found is not None:
            raise ValueError("invalid value for antigravity_homes: %s: %s" % (entry["alias"], PROBLEMS[found]))
        folder = identity(entry["path"])
        if folder is None:
            raise ValueError("invalid value for antigravity_homes: %s: %s" % (entry["alias"], PROBLEMS[MISSING]))
        if folder in seen:
            raise ValueError(
                "invalid value for antigravity_homes: %s: that is the same folder as %s"
                % (entry["alias"], seen[folder])
            )
        seen[folder] = entry["alias"]
