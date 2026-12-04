# Agent Auto Resume changelog

## v1.1.0 — Antigravity CLI/ACP auto-resume and proactive usage meter

> **Antigravity CLI auto-resume and proactive quota meter.** Watch and resume Antigravity CLI/ACP conversations via `agy.exe`, and poll Antigravity quota proactively in the Usage Meter.

**Kind:** New features

Antigravity CLI and ACP homes (`%USERPROFILE%\.gemini\antigravity-cli`) now support guarded non-interactive auto-resume via `agy.exe --resume=<uuid> --print=...` when no Desktop IDE daemon is paired, with presence-lock, in-progress turn, and queued-input checks. The optional Advanced Usage Meter now polls Antigravity quota proactively alongside Codex (including when Codex is closed or disabled), displays Antigravity 5-hour and weekly remaining quota in the tray tooltip, popup, and Dashboard, and raises near-limit warnings independently of Codex wrap-up/pause actions.

## v1.0.0 — First independent release

> **First independent release.** Agent Auto Resume for Windows includes Codex and Antigravity recovery in one installation.

**Kind:** New features · Feature changes

The Dashboard includes the optional features previously packaged separately. They start off on a fresh installation. Open **Advanced features** to review and enable them individually. Updates preserve your choices. The installer and ZIP contain the same program and use one update channel.

## v0.6.26 — Independent Windows application

> **Independent Windows application.** This development build tracks interrupted Codex and Antigravity work on Windows.

**Kind:** New features

The development build introduces its own install directory, settings window, notification identity, startup registration, protocol, shortcuts, plugin and update repository. The taskbar and tray pulse the indicator on the Agent icon. Install and removal reject a Codex Auto Resume installation. The two applications coordinate recovery through the same per-Codex-home lock.

The initial version number follows the upstream baseline. See the [maintenance record](../PROJECT_STATUS.md) for coexistence checks and the [upstream changelog](https://github.com/ZhangShuo-Master/Agent-auto-resume-windows/blob/main/docs/UPSTREAM_CHANGELOG.md) for earlier releases.
