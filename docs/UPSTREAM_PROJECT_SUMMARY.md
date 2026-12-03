# Upstream Project Summary: `codex-auto-resume-windows`

- **Repository**: `https://github.com/songyb111-gachon/codex-auto-resume-windows`
- **Inspected Version / Commit**: `v0.6.26` (`b919fb759`, `2026-11-28`)
- **Platform**: Windows (`Python 3.13+` standard library backend + `.NET Framework 4` C# 5 WinForms GUI/launcher)

---

## 1. High-Level Purpose & Interaction Model

`codex-auto-resume-windows` monitors local Codex Desktop and CLI conversation databases on Windows, detects interrupted or limit-blocked turns, verifies eligibility and delivery safety against the live Codex engine, and automatically submits continuation prompts without changing user workflows or interfering with active sessions.

Key user interaction principles observed in the upstream codebase:
- **Zero-configuration default monitoring**: Watches the default Codex home (`config.codex_home()`, typically `%USERPROFILE%\.codex`), plus up to `homes.MAX_EXTRA` (2) user-configured extra Codex homes in `codex_homes` stored as path + SHA-256 `home_key`.
- **Single-writer SQLite state (`store`)**: Persists interruption records, attempt timelines, settings, and runtime state under the product's own state folder (`Paths`), decoupled from Codex's own databases (opened read-only).
- **Rich native Windows surface without stealing focus**:
  - **System Tray Icon & Popup Menu** (`src/codex_auto_resume/ui/tray/`, `src/codex_auto_resume/ui/popup/`)
  - **Non-intrusive Toast / Recovery Cards** (`src/codex_auto_resume/ui/card/`)
  - **C# WinForms Dashboard & Installer** (`gui/*.cs`, compiled into `CodexAutoResumeSettings.exe` via `build/make_gui.ps1` using `gui/window.sources`)
  - **MCP Server** (`src/codex_auto_resume/mcp/server.py`, native launcher `codex-auto-resume-mcp.exe` via `gui/McpLauncher.cs`) exposing tools and UI snapshots to Codex
  - **JSON Control CLI Bridge** (`src/codex_auto_resume/controlcli.py`) connecting C# GUI, CLI, and Python runtime over structured stdout JSON contracts.

---

## 2. Architecture & Module Breakdown (`src/codex_auto_resume/`)

### 2.1 Core Packages
- **`config.py` / `homes.py` / `settings.py` / `settings_schema.py`**:
  - `Paths` manages product-owned state files (`owned_state_files()`), Codex home resolution (`ENV_HOME`, `codex_home()`), and executable discovery (`ENV_CODEX_EXE`, `discover_codex_exe()`).
  - `settings.py` defines `FIELDS`, `RANGES`, `validate_update()`, `NOT_YET_OFFERED`, `ROW_ACTION_FIELDS`, `DASHBOARD_ONLY` (e.g., `codex_homes`), and `describe()`.
  - `settings_schema.py` organizes user settings into UI groups (`recovery`, `notifications`, `appearance`, `windows`, `limits`, `continuation`, `general`, `advanced`).
- **`domain/` & `failures.py`**:
  - `domain/ids.py`: canonical `ThreadId`/`TurnId` UUIDs, `interruption_id`, recovery marker strings, `client_id`.
  - `domain/gates.py`: gate evaluation helpers (`birth_stop`, `gate_budgets`, `first_refusal`).
  - `domain/plug.py`: extension plug interface (`Point` enum with 22 extension points, supporting the `standard` vs `advanced` edition split documented in `docs/EDITIONS.md`).
  - `failures.py`: classifies failure categories (`usage_limit`, `rate_limit_transient`, `timeout`, `server_5xx`, `network_transient`, `stream_interrupted`), unknown-code handling (`unknown_code`), and admissibility/reset rules (`admits`, `takes`, `reset_verified`).
- **`codex/` (Read-Only Source + Transport Adapter)**:
  - `codex/paths.py`, `codex/history.py` (`LocalSource`), `codex/eligibility.py`, `codex/payload.py`, `codex/errors.py`, `codex/usage.py`, `codex/pairing.py`, `codex/transport.py` (`Backend`), `codex/appserver.py`.
  - `LocalSource` performs read-only queries against Codex's SQLite stores (`state_*.sqlite` / `history.jsonl`) and exposes normalized methods (`latest`, `latest_failures`, `passed_over`, `identity`, `projection_fresh`, `queue_state`, `marker_rows`, `later_turns`, `turn_observation`, `taken`, `newer_than_engine`, `rescan_evidence`, `task_print`, `context_tokens`, `elsewhere`).
  - `Backend` inspects the official Codex executable, pairs with local app-server IPC/process identity (`app_identity`, `engine_checks`, `last_checks`), queries thread load state (`loaded` -> `"loaded" | "notLoaded" | "unknown" | "elsewhere"`), session lock holder (`holder` -> `"none" | "session" | "ours" | "unknown"`), reads usage windows (`usage`), submits continuations (`send`), and cancels queued items (`delete_queue`).
- **`engine/` (Core Detection, Gatekeeping, Dispatch & Delivery State Machine)**:
  - `detect.py`, `dispatch.py` (`DispatchMixin`), `delivery.py`, `reconcile.py`, `outcome.py`, `impossible.py`.
  - Strict safety invariant enforced across tests: **only `DispatchMixin.dispatch` calls `.send(...)`**, after passing every eligibility, `notLoaded` / session-holder, quota/reset, cooldown, budget, and plug/ledger check.
  - Also protects active sessions (`loaded == "loaded"` refuses silent background hijack; `loaded == "elsewhere"` routes carefully via `routes.py` / `tosession.py` where permitted).
- **`store/` (Persistent State & Concurrency Control)**:
  - `store/schema.py` (schema v5, `READABLE_FROM = 5`, `MARK = 0x43410000`), `store/columns.py`, `store/watcher.py`, `store/ledger.py`.
  - Stores interruptions keyed cleanly with `home_key` (64-char SHA-256 hex digest of normalized home path) and supports multiple homes seamlessly inside unified pending/history tables and summaries.
- **`runtime/` (`App`, `Homes`, `WatchLoop`)**:
  - `runtime/app.py`: owns the primary `App` coordinator (`Engine(source, backend, store, ...)`), tray lifecycle (`_start_tray`), compatibility gating, and backoff timers (`ELSEWHERE_FIRST_WAIT`, `ELSEWHERE_LONGEST_WAIT`).
  - `runtime/homes.py`: `Homes` manages additional configured homes (`extra` homes), instantiating independent `App` instances with derived `source.elsewhere(path)` + `backend` + shared `store`, syncing settings and running `tick()`/`watch()` alongside the primary home.
  - `runtime/loop.py`: `WatchLoop` orchestrates initialization, wake-up reconciliation (`waking`), filesystem watching (`engine.watch()` and `homes.watch()`), main loop tick (`engine.tick()` + `self._other_homes(store)`), and periodic impossible-state checks.
- **`control/` & `commands/` & `mcp/`**:
  - `control/watcher.py`, `control/records.py`, `control/policy.py`, `control/wire.py`: implements `Control`, record descriptions with home badges (`_described`), TypedDict wire schemas, and validation policies (including `DASHBOARD_ONLY` enforcement).
  - `controlcli.py`: CLI subcommands backing both user CLI and the C# Dashboard (`_labels()`, status, pending, history, settings update, actions, checks).
  - `mcp/server.py`: exposes typed read/control tools over stdio MCP, strips/masks path settings (`PATH_SETTINGS`), blocks `DASHBOARD_ONLY` settings from remote AI modification, and never performs external network requests.
- **`compat/` & `ownreport/` & `brand/` & `win/`**:
  - `compat/` evaluates tested engine compatibility tiers & evidence (`docs/evidence/`).
  - `ownreport/` produces local read-only compatibility/diagnostic reports.
  - `win/` wraps ctypes Win32 APIs (ACL/file ownership checks in `win/homelock.py`, Authenticode checks, job-object detection, power management, memory guard, process tree inspection).

---

## 3. Native C# UI, Localization & Editions

- **Dashboard & Settings UI (`gui/*.cs`)**:
  - `gui/Dashboard.cs`, `gui/DashboardPages.cs`, `gui/SettingsPage.cs`, `gui/SettingsHomes.cs`, `gui/SettingsPower.cs`, etc.
  - `SettingsPage.cs` dynamically builds UI controls from `controlcli` `describe()` settings metadata (`recovery`, `notifications`, `appearance`, `windows`, `limits`, `continuation`, `general`, `advanced`), while dedicated sections such as `SettingsHomes.cs` manage `DASHBOARD_ONLY` settings (`codex_homes`).
  - Compiled directly via `.NET Framework 4` `csc.exe` (`build/make_gui.ps1`, source manifest `gui/window.sources`, asserted by `tests/test_guiscan.py`).
- **22-Language Localization (`locales/*.json` + `build/l10n/`)**:
  - `locales/en.json` plus 21 translations (`src/codex_auto_resume/locales/*.json` / `locales/*.json`), verified by `build/l10n.py check` and `tests/test_l10n.py` using SHA-256[:16] source-string bases in `build/l10n/<locale>.basis.json`.
- **Standard vs Advanced Editions (`docs/EDITIONS.md`, `advanced/`)**:
  - Standard edition (`src/`) operates strictly with neutral plug hooks (`domain/plug.py`), keeping advanced heuristics isolated in `advanced/src/` (`tests/test_edition.py`, `tests/test_edition_audit.py`).

---

## 4. Critical Structural, Security & Compatibility Invariants Enforced by Tests

1. **Zero Unauthorized Networking (`tests/test_privacy_claims.py`)**:
   - Recovery runtime prohibits external HTTP/socket telemetry; all network imports (`socket`, `http`, `ssl`, `urllib`, etc.) and `http(s)://` URLs in shipped files are strictly audited.
2. **One Sender Guarantee (`tests/test_structural_invariants.py` - `OneSenderTests`)**:
   - Only `DispatchMixin.dispatch` in `engine/dispatch.py` may call `.send(...)`.
3. **One SQL Home Rule (`tests/test_codex_schema.py` - `OneHomeForTheSqlTests`)**:
   - Direct SQL queries outside `store/` are restricted to explicitly registered adapter/probe/report modules (`codex/history.py`, `compat/probes.py`, `ownreport/reading.py`).
4. **Repository File Hygiene (`tests/srcscan.py`, `tests/test_guiscan.py`, `tests/test_no_console_windows.py`)**:
   - Every Python file under `src/` must be Git-tracked (`git ls-files`); C# top-level type & partial-class counts are pinned; all child subprocess spawns must hide console windows (`CREATE_NO_WINDOW`).
5. **Closed Vocabularies & Wire Compatibility (`tests/test_vocabulary.py`, `tests/test_defaults_golden.py`, `tests/test_wire_goldens.py`, `tests/test_wire_types.py`, `tests/test_consumer_fields.py`)**:
   - Closed state/reason/home-state sets, setting defaults, and every `controlcli`/`mcp` JSON schema and golden payload are regression-tested across CI (`standard`, `advanced`, `release` lanes via `scripts/test_parts.py`).
