# Agent Auto Resume changelog

## v1.1.4 — CI reliability, RTL layout, and test isolation

> **CI reliability, RTL layout, and test isolation.** Fix RTL mirrored control placement, status-header mark rendering, unified single-package audit checks, and Antigravity test isolation for full CI verification.

**Kind:** Bug fixes

Fixed right-to-left (RTL) mirrored layout positioning in `gui/SoftLayout.cs`, `gui/SettingsHomes.cs`, and `gui/SettingsAntigravity.cs` along with status-header mark bounds in `gui/Marks.cs` and `gui/SoftDays.cs`; hardened `gui/ProductIdentity.cs` to validate complete plugin manifests with RFC-8259 JSON structure checks before launching helpers; aligned single-package build, WinGet manifest, and audit checks with the unified distribution layout; reused `domain.states.epoch` for Antigravity timestamp validation; isolated test harnesses from host Antigravity installations; and resolved CI workflow and modal focus probe edge cases while keeping all 22 interface languages and dual-engine Codex + Antigravity monitoring intact.

## v1.1.3 — Paused tray attention priority

> **Paused tray attention priority.** Surface held items and valid self-check blocks before Paused in tray snapshots and tooltips across paused states.

**Kind:** Bug fixes

Aligned paused-state tray icon and tooltip attention priority (`snapshot_activity` in `src/codex_auto_resume/ui/popup/model.py` and `tooltip_parts` in `src/codex_auto_resume/ui/tray/words.py`) with the Desktop Dashboard and header lights: when automatic recovery is paused (`enabled=false`, including when both monitored agents are off), pending items waiting for user confirmation (`held`) or valid self-check blockers (`blocked`) raise `attention` and prepend `Needs your attention` to the tray tooltip ahead of `Paused`, while keeping `app_server_unmatched` gated behind `enabled=true` per `domain/public.py`.

## v1.1.2 — Watcher state fixes and RTL alignment

> **Watcher state fixes and RTL alignment.** Freeze Settings watcher intent on Save, sync watcher status in Settings, improve partial-save and no-agents wording, prioritize tray attention alerts, and fix RTL button spacing.

**Kind:** Bug fixes

Fixed six edge cases identified in the `v1.1.1` independent review: saving unrelated settings while an external stop/start arrives no longer reverts the watcher switch; Settings-page `RefreshFailure` polling now syncs `KnowWatcher` while preserving unsaved moves; partial save failures where `start-watcher` or `stop-watcher` fails now report specific `settings.watcher_start_failed` / `settings.watcher_stop_failed` messages; tray `snapshot_activity` and `tooltip_parts` now prioritize `held`, `unmatched`, and `blocked` attention reasons before no-agents paused wording; the tray popup and MCP recovery card use no-agents wording and suppress `observe_only` promises when both agents are disabled; and Overview's Stop watcher button removes double-mirrored margin so Arabic and Hebrew RTL layouts keep full 12 px spacing alongside `WindowAudit.AuditOverviewStop`.

## v1.1.1 — Watcher master switch and overview stop control

> **Watcher master switch and overview stop control.** Control the background watcher from Settings and Overview, and show a paused no-agents state when both Codex and Antigravity are disabled.

**Kind:** Feature changes · Bug fixes

Settings → Automatic recovery → **Monitored agents** now provides a top-level **Watcher** master switch with higher priority than the individual Codex and Antigravity toggles: turning it off disables the subordinate agent toggles and stops the background watcher on Save, while turning it on enables them and starts the watcher on Save. **Overview → Right now** also places a **Stop watcher** button directly beside Pause/Resume recovery while the watcher runs (and swaps to Start watcher when stopped). When the watcher is running with both Codex and Antigravity turned off, the Dashboard header, Right now card, taskbar indicator, tray tooltip/popup, and Codex MCP panel consistently report a paused no-monitored-agents state rather than active interruption monitoring.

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
