# Antigravity Integration Architecture & Design

- **Project**: `Agent-auto-resume-windows` (based on `codex-auto-resume-windows` `v0.6.26`, commit `b919fb759`)
- **Goal**: Add monitoring, eligibility verification, quota checking, and safe auto-resumption for **Google Antigravity** (Desktop IDE `%USERPROFILE%\.gemini\antigravity` and CLI/ACP `%USERPROFILE%\.gemini\antigravity-cli`) **alongside Codex**, without altering existing Codex workflows or user interaction logic.
- **Status**: **Design Approved (Revised after Codex Round 1 Review `task_22a66064aa13` / `ctx_679fcb8f50a7`)**.

---

## 1. Design Principles & Non-Breaking Guarantees

1. **Zero Interaction Disruption**:
   - Tray icon, popup menu, notification cards, C# WinForms Dashboard (`CodexAutoResumeSettings.exe`), `controlcli` wire formats, MCP tools (`codex-auto-resume-mcp`), and existing Codex settings preserve existing UX and golden wire contracts.
   - Antigravity homes are discovered automatically outside `codex_homes` (`MAX_EXTRA = 3`, `MAX_HOMES = 4`), toggled via `"antigravity_enabled"` and optional `"agy_exe"`.
2. **Engine Reuse over Re-implementation**:
   - Integrates through `engine.Engine` using dedicated read-only `antigravity.LocalSource` and `antigravity.Backend` adapters plus multi-home orchestration in `runtime/homes.py` (`Homes`).
   - All core safety gates (consent, quiet hours, postponement, cancellation, cooldowns, attempt budgets, `loaded`/`app_identity` pairing, durable store claim, `presend_problem`, and `DispatchMixin.dispatch` single-sender safety) apply uniformly.
3. **Provider Isolation**:
   - If Codex is not installed or fails initialization while Antigravity homes are active, `WatchLoop` degrades Codex gracefully without skipping `Homes` or failing Antigravity `--once` runs, while preserving exact upstream fail-closed behavior (`EXIT_ERROR = 1`) when neither provider is available.
4. **Strict Structural & Privacy Compliance**:
   - Enforces `OneSenderTests`, `OneHomeForTheSqlTests`, `SUBPROCESS` allowlist, `test_privacy_claims.py` (literal loopback `127.0.0.1` client-only IPC), `test_privacy_bare_hosts.py` (no bare non-allowlisted domain literals in `src/`), `test_no_console_windows.py` (`CREATE_NO_WINDOW`), `test_l10n.py` (22 locales + 21 basis digests), `test_defaults_golden.py`, `test_wire_goldens.py`, `test_wire_types.py`, `test_consumer_fields.py`, `test_guiscan.py`, and edition separation.

---

## 2. Verified Antigravity Local Storage, Protobuf Schema & IPC Ground Truth

Verified directly against local installation (`agy.exe v1.5.22`, `%USERPROFILE%\.gemini\antigravity*`):

| Artifact / Endpoint | Desktop IDE (`antigravity`) | CLI / ACP (`antigravity-cli`) |
| --- | --- | --- |
| Home Directory | `%USERPROFILE%\.gemini\antigravity` | `%USERPROFILE%\.gemini\antigravity-cli` |
| Executable | `%LOCALAPPDATA%\Programs\antigravity\Antigravity.exe` + `resources\bin\language_server.exe` | `%LOCALAPPDATA%\agy\bin\agy.exe` |
| Summaries DB | `<home>\conversation_summaries.db` (`conversation_summaries`) | `<home>\conversation_summaries.db` (`conversation_summaries`) |
| Steps DB | `<home>\conversations\<uuid>.db` (`steps`) | `<home>\conversations\<uuid>.db` (`steps`) |
| Transcript Log | `<home>\brain\<uuid>\.system_generated\logs\transcript.jsonl` | `<home>\brain\<uuid>\.system_generated\logs\transcript.jsonl` |
| Live Server Discovery | `<home>\daemon\hub_<port>.json` + Win32 TCP listener/PID + `GetStatus` | `<home>\daemon\hub_<port>.json` + `presence\<uuid>.lock` |
| Loopback IPC | Connect RPC HTTP+JSON on `127.0.0.1` (`/exa.language_server_pb.LanguageServerService/*`, `Connect-Protocol-Version: 1` + CSRF headers) | Live Connect RPC on `127.0.0.1` when paired |
| Quota Summary | `RetrieveUserQuotaSummary` RPC on paired live server | `RetrieveUserQuotaSummary` RPC or fallback `agy.exe usage --json` |

### Verified Protobuf & Enum Ground Truth (`conversations/<uuid>.db` `steps`)
- `steps` columns: `(idx, step_type, status, has_subtrajectory, metadata, error_details, permissions, task_details, render_info, step_payload, step_format)`.
- **`CortexStepStatus`**: `0=UNSPECIFIED`, `1=PENDING`, `2=RUNNING`, `3=DONE`, `4=INVALID`, `5=CLEARED`, `6=CANCELED`, `7=ERROR`, `8=GENERATING`, `9=WAITING`, `11=QUEUED`, `12=INTERRUPTED`.
- **`CortexStepType`**: `14=USER_INPUT`, `15=PLANNER_RESPONSE`, `17=ERROR_MESSAGE`, `21=RUN_COMMAND`, `23=CHECKPOINT`, `38=MCP_TOOL`, `82=NOTIFY_USER`, `86=FILE_CHANGE`, `101=SYSTEM_MESSAGE`, `126=EDIT_NOTEBOOK`, `128=WRITE_BLOB`, `132=GENERIC`.
- **`CortexStepSource`** (`CortexStepMetadata` field `3`): `2=MODEL`, `3=USER_IMPLICIT`, `4=USER_EXPLICIT`, `5=SYSTEM`, `6=SYSTEM_SDK`.
- **`CortexStepMetadata`** (`steps.metadata` / `Step` field `5`): `1=created_at`, `3=source`, `6=viewable_at`, `7=finished_generating_at`, `8=completed_at`, `9=model_usage`, `11=generator_model`, `12=execution_id` (36-char UUID), `13=requested_model`, `32=started_at`.
- **`Step`** (`steps.step_payload`): `1=step_type`, `4=status`, `5=metadata`, `19=user_input` (`CortexStepUserInput`: `1=query`, `2=user_response`, `3=items[TextOrScopeItem{1=text}]`, `6=is_queued_message`, `19=client_message_id`), `24=error_message` (`CortexStepErrorMessage`: `3=error` [`CortexErrorDetails`], `4=should_show_model`, `5=should_show_user`).
- **`CortexErrorDetails`** (`steps.error_details` / `Step.24.3`): `1=user_error_message`, `2=short_error`, `3=full_error`, `4=is_benign`, `7=error_code` (`429`, etc.), `9=model_error_message`, `10=rpc_error_details` (JSON payloads with `@type` ending `/google.rpc.ErrorInfo` carrying `reason: "QUOTA_EXHAUSTED"` + `metadata.quotaResetTimeStamp` / `quotaResetDelay` / `model`, and `/google.rpc.RetryInfo` carrying `retryDelay`).

---

## 3. Target Module Layout: `src/codex_auto_resume/antigravity/`

| Module | Responsibility |
| --- | --- |
| `__init__.py` | Exports public `LocalSource`, `Backend`, and discovery helpers |
| `paths.py` | Discovers `.gemini/antigravity` & `.gemini/antigravity-cli`, `agy.exe`, and official server binaries; respects `CODEX_AR_ANTIGRAVITY_ROOT` & `CODEX_AR_AGY_EXE` plus hermetic isolation when `CODEX_HOME` is overridden in tests |
| `protobuf_lite.py` | Bounded wire-format protobuf decoder for `Step`, `CortexStepMetadata`, `CortexStepUserInput`, and `CortexErrorDetails` (never returns user prompt strings) |
| `failures.py` | Maps error blobs, step status, and transcript errors to upstream closed categories (`usage_limit`, `rate_limit_transient`, `server_5xx`, `timeout`, `network_transient`, `stream_interrupted`), excluding benign/cancelled entries |
| `history.py` | `LocalSource(home_path)`: read-only SQLite (`?mode=ro`, no `immutable=1`) + `transcript.jsonl` adapter implementing the full 25-method Engine Source contract |
| `loopback.py` | Client-only `http.client.HTTPConnection` locked to `127.0.0.1` + closed 5-RPC allowlist (`GetStatus`, `RetrieveUserQuotaSummary`, `GetAllCascadeTrajectories`, `SendUserCascadeMessage`, `DeleteQueuedUserInputStep`), no redirects, <= 2 MB read cap, pre-connect vs post-write error distinction |
| `pairing.py` | Reads `daemon/hub_*.json` & `presence/<uuid>.lock`; binds PID, process creation time, official binary check, Win32 `GetExtendedTcpTable` listener PID (`win/kernel.py:tcp_listener_pid`), and live `GetStatus` verification; fails closed on ambiguous hubs or unreadable locks |
| `usage.py` | Parses `RetrieveUserQuotaSummary` RPC and `agy.exe usage --json` (`NO_WINDOW`, `ANTIGRAVITY_DISABLE_TELEMETRY=1`) into `bucket in {"premium", "other"}`, `window in {"primary", "secondary"}` (`300`, `10080`) with fail-closed reset/fraction checks |
| `cli_delivery.py` | Windowless (`NO_WINDOW`), telemetry-disabled (`ANTIGRAVITY_DISABLE_TELEMETRY=1`) non-interactive exact-UUID launcher (`agy.exe --resume=<uuid> --disable-slash-commands --output-format=json --print=<prompt>`) for CLI/ACP conversations |
| `transport.py` | `Backend`: implements `engine_checks`, `last_checks`, `app_identity`, `loaded`, `holder`, `usage`, `send(..., launch_guard=...)`, and `delete_queue`, plus guarded CLI/ACP fallback for `kind == "cli"` homes without `daemon/hub_*.json` |

---

## 4. Corrected Readiness, Delivery & Turn Ownership Contracts (Codex Round 1 Fixes)

1. **`app_identity()` and `loaded(thread_id, app)` Gate Alignment (`engine/dispatch.py`, `engine/routes.py`, `engine/reconcile.py`)**:
   - Upstream `DispatchMixin._attempt` and `RoutesMixin._still_where` require **`app_identity() != None`** and **`loaded() == "loaded"`** for standard-edition dispatch.
   - `app_identity()` returns a stable `{"pid", "created", "port"}` dict ONLY when a single verified live `language_server` is paired (`app_look = "matched"`). Offline recovery stays disabled cleanly in `waiting_for_app` for Desktop IDE homes without a paired server; for `kind == "cli"` (`antigravity-cli`) homes with an official/configured `agy.exe` and matching CLI home, `app_identity()` reports `mode="cli"` when unpaired so CLI / ACP sessions (`agy.exe acp`) without `daemon/hub_*.json` can still safely recover once idle and unlocked (`cli_delivery.launch_cli_resume`, non-blocking `Popen`, `cli_procs` in-flight guard).
   - When paired with `app`:
     - `"unknown"` if pairing changed, `presence/<thread_id>.lock` is unreadable, or `GetAllCascadeTrajectories` RPC fails;
     - `"notLoaded"` if `conversations/<thread_id>.db` is absent;
     - `"loaded"` if no foreign lock holds `thread_id` AND (`status == "CASCADE_RUN_STATUS_IDLE"` with `not_fully_idle` falsy, OR our own queued item `status == 11` is tracked in `steps`);
     - `"elsewhere"` if trajectory is `RUNNING`/`BUSY`/`CANCELING`, `not_fully_idle`, or held by a foreign lock without our queued item (blocking dispatch cleanly!).
2. **Immediate Live Delivery & Cancellable Queue Support**:
   - `Backend.send` re-verifies `launch_guard()`, `pair_home()`, `tcp_listener_pid`, `presence_holder`, `foreign_queued == 0`, and live `IDLE` state immediately before writing the HTTP request, re-checking `launch_guard()` at the final send boundary.
   - Uses immediate `deliveryStrategy: "MESSAGE_DELIVERY_STRATEGY_UNSPECIFIED"` (`continueExecution: True`) so requests are never silently deferred behind user input.
   - Queued user steps (`status == 11` in `steps`) expose deterministic `queue_id = uuid5(QUEUE_NS, f"{thread_id}:{step_idx}")` via `queued_rows` / `queue_row`, and `Backend.delete_queue` cancels them via `DeleteQueuedUserInputStep`.
   - Connect-refused pre-write errors return `not_started`; post-write timeouts/ambiguous responses return `submission_unknown` without retry.
3. **Durable Turn Grouping & Source Contract (`history.py`)**:
   - Groups `steps` (`status != 11`) into turns starting at `idx == 0`, any `step_type == 14`, or a new `execution_id` UUID; attaches `step_type == 17` errors without `execution_id` to the active turn as `failed`.
   - Durable `ordinal = turn_start_idx` and deterministic `turn_id = uuid5(TURN_NS, f"{thread_id}:{turn_start_idx}")`.
   - Implements the complete 25-method call-site matrix: `latest`, `latest_failures`, `passed_over`, `stalled_turns`, `identity` (`name=None`, `project`, `cwd_basename` — never exposing prompt-derived `title`/`preview`), `project_key`, `task_facts`, `progress`, `reset_hint`, `marker_rows`, `queued_rows`, `queue_row`, `foreign_queued`, `later_turns`, `turn_observation`, `turn_progress`, `turn_item_counts`, `turn_markers`, `marker_presence`, `projection` (no `immutable=1`, validates WAL/DB readability + transcript catch-up), `activity`, `taken`, `newer_than_engine`, `rescan_evidence`, `elsewhere`.

---

## 5. Multi-Home Runtime, Control Injection, Settings & Verification

- **`Homes` (`runtime/homes.py`) & `WatchLoop` (`runtime/loop.py`)**:
  - `Homes` keeps `configured()` (`codex_homes`, `MAX_EXTRA = 3`) separate from `discovered_antigravity()`, keeping `Homes.heartbeat()` scoped to `MAX_HOMES = 4` Codex homes while allowing up to 6 total engines (4 Codex + 2 Antigravity) to run in `Homes.runs`.
  - Disabling `antigravity_enabled` retires waiting records (`home_removed`); temporary directory absence stops the run without cancelling waiting records.
  - `WatchLoop` isolates Codex startup failures when Antigravity homes are running.
- **`Settings` / `MCP` / `Control` / Dual-Agent GUI Parity**:
  - Adds `"codex_enabled": (True, _boolean)` (`group="agents"`), `"antigravity_enabled": (True, _boolean)` (`group="agents"`), `"antigravity_auto_discover": (True, _boolean)` (`DASHBOARD_ONLY`), `"antigravity_homes": ([], ...)` (`DASHBOARD_ONLY`, `antigravity_homes.py`), `"codex_exe"`, and `"agy_exe"` (`group="advanced"`, `PATH_SETTINGS`). Excludes agent toggles and Antigravity home lists from MCP writes (`settings_schema()` + `_tool_update_settings`), preserves both `codex_homes` and `antigravity_homes` across `restore_defaults()`, and masks `antigravity_homes` + `agy_exe` in `diagnostics.collect()`.
  - Exposes read-only `"antigravity-status"` (`controlcli.WITH_ARGUMENT`, `control/wire.py:AntigravityStatusView`, `antigravity/compat.py`) to power Dashboard Overview (`nowEngine` + `nowAntigravity`), Diagnostics (`Health` + `Antigravity compatibility` card), and Settings (`Monitored agents`, `Antigravity homes`, `Engine executables` via `gui/SettingsAntigravity.cs`).
  - Splits protobuf trajectory decoding into `src/codex_auto_resume/antigravity/trajectory.py` to keep `antigravity/history.py` within module size limits.
  - `control/records.py` resolves Antigravity home readers & badges through `source.extra_home(home_key)` injected by `controlcli._labels()`, tray, `rescan.sources_for`, and `checkup.sources_for`—never importing `antigravity` or `engine` inside `control/`.
  - Localizes all new and updated dual-agent UI strings across all 22 `locales/*.json` + 21 `build/l10n/*.basis.json`.
- **Verification & Release Packaging**:
  - Dedicated hermetic suites (`tests/antigravitysim.py`, `test_antigravity_source.py`, `test_antigravity_pairing.py`, `test_antigravity_usage.py`, `test_antigravity_engine_e2e.py`, `test_antigravity_runtime.py`, `advanced/tests/test_advanced_antigravity_meter.py`), upstream invariant/golden/GUI/L10n/control suites, layout & visual screenshot checks, and proactive `usage_meter` Antigravity quota polling (`advanced/src/codex_auto_resume_advanced/state/agmeter.py` atomic B10-allowlisted sidecar, independent of `codex_enabled` and `UsageWrapUp`/`UsagePause`).
