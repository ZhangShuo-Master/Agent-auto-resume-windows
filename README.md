<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/logo-dark.png">
    <img src="assets/logo.png" alt="Agent Auto Resume" width="96">
  </picture>
</p>

<h1 align="center">Agent Auto Resume</h1>

<p align="center"><b>Automatically resume interrupted OpenAI Codex and Google Antigravity tasks on Windows after a usage limit resets.</b></p>

<p align="center">
<a href="https://github.com/ZhangShuo-Master/Agent-auto-resume-windows/actions/workflows/test.yml"><img src="https://github.com/ZhangShuo-Master/Agent-auto-resume-windows/actions/workflows/test.yml/badge.svg" alt="tests"></a>
<a href="https://github.com/ZhangShuo-Master/Agent-auto-resume-windows/releases/latest"><img src="https://img.shields.io/github/v/release/ZhangShuo-Master/Agent-auto-resume-windows?label=release" alt="latest release"></a>
<a href="#install"><img src="https://img.shields.io/badge/platform-Windows%2010%20%7C%2011-0078d4" alt="platform: Windows 10/11"></a>
<a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-green" alt="license: MIT"></a>
<a href="https://github.com/ZhangShuo-Master/Agent-auto-resume-windows/blob/main/docs/GUIDE.md#languages"><img src="https://img.shields.io/badge/languages-22-0891b2" alt="languages: 22"></a>
</p>

<p align="center"><sub>22 interface languages: English · 한국어 · 日本語 · 简体中文 · 繁體中文 · Español · Deutsch · Français · Português (Brasil) · Русский · Italiano · Türkçe · Polski · Українська · Tiếng Việt · Bahasa Indonesia · العربية · עברית · فارسی · Čeština · Magyar · ไทย</sub></p>

<details>
<summary><b>中文简介 (Chinese Overview)</b></summary>

**Agent Auto Resume 1.1.4** 是一款独立运行的 Windows 桌面应用，用于同时监控并在配额重置或临时故障恢复后自动续跑 **OpenAI Codex**（桌面端 / CLI）与 **Google Antigravity**（桌面 IDE `%USERPROFILE%\.gemini\antigravity` 与 `agy` CLI / ACP `%USERPROFILE%\.gemini\antigravity-cli`）任务。

- **双引擎监控与安全续跑**：
  - **Codex**：只读读取本地状态，按 Codex 自身报告的重置时间等待，确认会话已加载且安全后，按精确会话 UUID 通过官方 `codex queue` 续跑（绝不猜 `--last`，绝不模拟键盘点击）。
  - **Google Antigravity**：自动发现桌面端与 CLI / ACP 数据目录（另支持最多 3 个自定义目录）；只读读取 WAL 安全模式的 `conversation_summaries.db`、`conversations/<uuid>.db`（受限 protobuf 解析，绝不读取用户提示词文本）与 `transcript.jsonl`；桌面端严格校验并配对本地 `127.0.0.1` 回环 `language_server`（`daemon/hub_*.json`、`presence/<uuid>.lock`、进程创建时间、官方可执行文件路径与进程文件名及 Win32 TCP 监听 PID 归属）后发送或撤销续跑；CLI / ACP 会话（无本地 `daemon/hub_*.json` 配对时）在确认无占用锁、无运行中 turn 且无排队输入后，通过无窗口 `agy.exe --resume=<uuid> --print=...` 非交互安全续跑。
- **双引擎仪表盘、主动用量监控与 1.1.4 单一发行包**：
  - **概览（Overview）**独立展示 `Codex engine` 与 `Antigravity engine` 状态，并在“当前”卡片直接提供 **暂停/继续恢复** 与 **停止监视程序**（未运行时切换为 **启动监视程序**）；当两个受监控代理均关闭时，头部、任务栏、托盘与 MCP 面板统一显示明确的暂停/未启用代理提示。**诊断（Diagnostics）**提供 Codex 兼容性与 8 项 Antigravity 兼容性检测卡片（`antigravity-status`）；**设置（Settings → 自动恢复 → 受监控代理）**顶部提供优先级高于单代理开关的 **监视程序** 总开关（关闭总开关会禁用下方 Codex / Antigravity 开关并在保存时停止后台监视程序），并支持 **Codex / Antigravity 主目录**与 **引擎可执行文件**（`codex.exe` / `agy.exe`）配置。
  - **主动用量计（Usage meter，可选高级功能）**支持定时主动轮询 Google Antigravity 5 小时与每周剩余配额（即使 Codex 关闭或被禁用时也可独立工作），并在托盘提示、弹窗与接近限额警告通知中清晰区分 Antigravity Gemini / 3P 配额，互不干扰 Codex 自身的停止/收尾动作。
  - 50 项可选高级功能已全部整合进 **1.1.4 单一安装包**（全新安装默认关闭，可在 **Advanced features** 页按需逐项开启）。
- **独立应用身份与安全共存**：独立安装至 `%USERPROFILE%\.agent-auto-resume`（主程序 `AgentAutoResumeSettings.exe`），拥有自定义图标与状态指示灯、独立 Windows 通知/启动项/卸载注册信息，并通过共享 `%LOCALAPPDATA%\codex-auto-resume\homes` 目录锁与原版 Codex Auto Resume 安全共存而不重复发送。详情见 [PROJECT_STATUS.md](PROJECT_STATUS.md)。
- **隐私承诺**：本地守护进程无遥测、无分析上报、无自动联网更新；Codex 用量与续跑流量经 Codex 发往 OpenAI，Antigravity IPC 严格限于本机 `127.0.0.1` 回环通信。

</details>

<p align="center">
<img src="docs/images/readme-motion.png" alt="The Agent Auto Resume Dashboard at work, drawn by the product's own code from synthetic sample data: the Overview with two recoveries waiting; the pointer opens Pending, right-clicks a waiting task to open its menu and closes it, presses Retry now while the header's light shows work in progress, scrolls Why it is waiting to its last check, opens the task's Timeline and closes it, then opens History, Statistics and Diagnostics, opens Settings and scrolls; it changes the interface language to Korean, saves, and the window opens again in Korean, where the pointer pauses recovery and resumes it" width="750"><br>
<sub>Exact conversation by UUID · OpenAI Codex & Google Antigravity · fails closed · no telemetry</sub>
</p>

An agent task stops mid-run because of a usage limit reset window or a temporary error at 3:14 AM.
You are away from the keyboard when the quota resets at 6:34 AM, and by morning the task is still
sitting right where it paused.

**Agent Auto Resume** is an independent Windows 10/11 desktop application (with a unified
Dashboard, system-tray watcher, notification cards, CLI, and optional Codex MCP plugin) that
monitors **both OpenAI Codex and Google Antigravity** and resumes the **exact same conversation**
once recovery is genuinely safe.

- **OpenAI Codex recovery**: waits for the exact reset time Codex itself reports (not a blind
  timer), verifies the thread is loaded and safe to resume, and sends one continuation message to
  **that exact conversation UUID** through the official `codex queue` command — never guessed
  with `--last`, never by typing into the Codex window.
- **Google Antigravity recovery (Desktop IDE & `agy` CLI / ACP)**: automatically discovers
  `%USERPROFILE%\.gemini\antigravity` and `%USERPROFILE%\.gemini\antigravity-cli` (plus up to 3
  custom folders), reads `conversation_summaries.db`, `conversations/<uuid>.db` (WAL-safe read-only
  SQLite with bounded protobuf trajectory decoding that never inspects user prompt text), and
  `transcript.jsonl`. It checks per-model quota via `RetrieveUserQuotaSummary` RPC or
  `agy.exe usage --json` (failing closed when a requested pool is absent). For paired Desktop IDE /
  daemon sessions, it binds strictly to a single verified local `language_server` on loopback
  `127.0.0.1` and sends or cancels queued steps over Connect RPC; for CLI / ACP conversations
  without a paired daemon, it delivers guarded non-blocking continuations via
  `agy.exe --resume=<uuid> --print=...` after verifying no presence lock, no active turn, and no
  queued input.
- **Temporary faults & fail-closed discipline**: beyond usage limits, it recovers temporary rate
  limits (HTTP 429), network failures, timeouts, 5xx server errors, and interrupted response streams
  — only when a specific, recoverable error is recorded. **It deliberately does not retry
  everything**, leaves user cancellations, approvals, permissions, policy errors, and unclassified
  failures untouched, waits when unsure, and never resends a message that may already have been
  delivered.

## What's in Agent Auto Resume 1.1.4

- **Dual-Agent Dashboard (`AgentAutoResumeSettings.exe`, 22 languages)**:
  - **Overview**: separate live status cards for **Codex engine** and **Antigravity engine**, a direct **Stop watcher** control beside **Pause / Resume recovery** (swapping to **Start watcher** while stopped), consistent paused/no-agents status when both agents are off, waiting recovery count, next check countdown, 7-day statistics, and recent recoveries.
  - **Pending, History & Statistics**: unified queue across all discovered and custom Codex and
    Antigravity homes with per-home labels, *Why it is waiting* readiness checklist, per-task
    timeline, Retry now, and cancellation controls.
  - **Diagnostics**: live health for both engines, **Codex compatibility** checks, and an 8-point
    **Antigravity compatibility** card (`antigravity-status`) covering installation detection, SQLite
    WAL readability, `agy usage --json`, loopback server pairing, presence locks, quota RPC, and
    loopback send/cancel paths.
  - **Settings**: top-level **Watcher** master switch under **Monitored agents** (prioritized above `Codex` and `Antigravity` toggles; disabling the watcher grays out the agent switches and stops the background watcher on Save, while enabling lets them monitor; Dashboard-only and excluded from MCP writes), **Codex homes** & **Antigravity homes** (auto-discovery plus up to 3 custom folders each), and **Engine executables** (`codex.exe` and `agy.exe` custom path or auto-detect, masked in diagnostics).
- **Single-Package 1.1.4 Distribution**: every release builds once with both engines and 50
  optional capabilities bundled in the same installer (proactive usage meter for both Codex and
  Antigravity 5-hour / weekly quotas, offline turn execution, mobile/Telegram/webhook/email
  notifications, loopback web view, scheduled sends, wake timer, sleep/shutdown after work
  coordinated across all active Codex + Antigravity homes, usage/token analytics, etc.). All
  optional features start **off** on a fresh install and can be reviewed and enabled individually
  under **Advanced features** (`docs/EDITIONS.md`).
- **Independent Windows Identity & Safe Coexistence**: installs into `%USERPROFILE%\.agent-auto-resume`
  with its own `AgentAutoResume` icon and animated status light, Start Menu entry, notification
  AUMID (`AgentAutoResume.Watcher` / `AgentAutoResume.Settings`), protocol (`agent-auto-resume:`),
  startup/uninstall entries, and plugin identity (`agent-auto-resume`), while coordinating Codex
  recovery locks cleanly through `%LOCALAPPDATA%\codex-auto-resume\homes` so it never double-sends
  alongside an existing Codex Auto Resume installation. See
  [project maintenance and coexistence checks](PROJECT_STATUS.md).

This page is the short version. **[The full guide](https://github.com/ZhangShuo-Master/Agent-auto-resume-windows/blob/main/docs/GUIDE.md)** has everything else: every
setting, the notification, the command line, the safety model and privacy in full.

|  |  |
| --- | --- |
| **Recovers** | Usage limits (`usage_limit`), temporary rate limits (HTTP 429), network failures, timeouts, temporary server errors (5xx), and interrupted response streams — for both **OpenAI Codex** and **Google Antigravity** (when a specific recoverable error is recorded) |
| **Engines & homes** | OpenAI Codex (`%USERPROFILE%\.codex` + custom homes via `codex queue` / App Server) and Google Antigravity (`%USERPROFILE%\.gemini\antigravity` Desktop IDE + `%USERPROFILE%\.gemini\antigravity-cli` CLI/ACP + custom homes over read-only SQLite + verified loopback `127.0.0.1` IPC) |
| **Never touches** | user cancellation · permission · approval · content policy · invalid requests · context length · permanent authentication failures · anything unclassified |
| **Identity** | exact conversation UUID only — never `--last`, never "the most recent one", never a title or a folder name; independent `AgentAutoResume` Windows identity & install folder |
| **Configure it** | the Dashboard (`AgentAutoResumeSettings.exe`) from the Start Menu, the settings panel inside Codex, or the command line (`codex-auto-resume` / `agent-auto-resume` bridge) |
| **Languages** | English · 한국어 · 日本語 · 简体中文 · 繁體中文 · Español · Deutsch · Français · Português (Brasil) · Русский · Italiano · Türkçe · Polski · Українська · Tiếng Việt · Bahasa Indonesia · العربية · עברית · فارسی · Čeština · Magyar · ไทย |
| **Privacy** | no telemetry, no analytics, no automatic update check. Setting it up from Codex downloads the release from GitHub, and *Check for updates* asks GitHub which release is newest, and reads its list of releases on api.github.com for a newer pre-release, only when you press it - and it then also refreshes the Codex compatibility data from raw.githubusercontent.com, sending nothing about your machine; *Install another version...* reads that whole list there when you open it and again when you confirm a version, and downloads only the version you confirmed. The standard watcher has no outbound internet network code (optional Advanced features that contact external notification or webhook hosts are off by default); Antigravity monitoring communicates strictly with the local `language_server` on loopback `127.0.0.1`, while Codex usage checks and resumed turns go to OpenAI through Codex, as Codex's traffic always does |

> [!IMPORTANT]
> **Honest readiness requirements, up front.** Agent Auto Resume does not use GUI automation or
> force windows open. For **Codex**, the Windows ChatGPT/Codex desktop app has to currently have
> that conversation open/loaded (or you can turn on the optional capability to
> [run it here while Codex is closed](https://github.com/ZhangShuo-Master/Agent-auto-resume-windows/blob/main/docs/EDITIONS.md#run-a-conversation-here-while-codex-is-closed)).
> For **Google Antigravity**, Desktop IDE recovery requires a paired live local `language_server`
> on `127.0.0.1` (`Antigravity` IDE daemon) with an idle trajectory and no foreign lock holding the
> conversation; CLI / ACP conversations (`%USERPROFILE%\.gemini\antigravity-cli`) require the
> official `agy.exe` CLI when no daemon is paired, with an idle conversation and no presence lock.
> [Why](#please-read-this-limitation-first).

## Install

**Windows 10/11 (x64). No Python needed. No administrator rights.**

Agent Auto Resume 1.1.4 includes Codex and Antigravity recovery in a single package. Optional
capabilities are included in the same installation and start off. Review and enable them
individually on the Dashboard’s **Advanced features** page ([Optional features](docs/EDITIONS.md)).

### With the setup program (recommended)

Download `AgentAutoResume-Setup-vX.Y.Z.exe` - the link is at the top of every
[release page](https://github.com/ZhangShuo-Master/Agent-auto-resume-windows/releases/latest) - and double-click it.
A setup window installs it for your Windows account only, with nothing to unzip. Run over an older version it
shows what is new before it updates, then restarts the watcher and reopens any Dashboard you had open; run over
the same version it offers **Repair** or **Remove**. It is not code-signed: if Windows says
*Windows protected your PC*, choose **More info**, then **Run anyway**.
[docs/VERIFY.md](https://github.com/ZhangShuo-Master/Agent-auto-resume-windows/blob/main/docs/VERIFY.md#before-you-run-a-downloaded-setup-program)
shows how to check it first.

<p align="center"><img src="docs/images/install-motion.png" alt="The setup window installing Agent Auto Resume, drawn by the window's own code: the Welcome page, Next, the choices before it installs, Install, the steps of the installation one after another as the bar fills, and the finished page with the watcher running and Open the Dashboard ticked" width="450"></p>

<details>
<summary><b>From Codex</b></summary>

Add the plugin, then ask Codex to **set up auto resume**.

```
codex plugin marketplace add ZhangShuo-Master/Agent-auto-resume-windows
codex plugin add agent-auto-resume@agent-auto-resume-windows
```

The plugin's setup script downloads the matching release from this repository over HTTPS, checks
its SHA-256 against the digest recorded for that version in
[`scripts/release.json`](https://github.com/ZhangShuo-Master/Agent-auto-resume-windows/blob/main/scripts/release.json),
and installs it for your Windows account only.

</details>

<details>
<summary><b>From the release archive</b></summary>

1. Download `AgentAutoResume-vX.Y.Z-win-x64.zip` from the
   [latest release](https://github.com/ZhangShuo-Master/Agent-auto-resume-windows/releases/latest).
2. Check it before you extract it, in PowerShell, in the folder you downloaded it to:

   ```powershell
   (Get-FileHash .\AgentAutoResume-vX.Y.Z-win-x64.zip -Algorithm SHA256).Hash
   ```

   The value must match the `.sha256` file published beside the archive and the digest for that
   version in [`scripts/release.json`](https://github.com/ZhangShuo-Master/Agent-auto-resume-windows/blob/main/scripts/release.json).
   [docs/VERIFY.md](https://github.com/ZhangShuo-Master/Agent-auto-resume-windows/blob/main/docs/VERIFY.md) has the full check.
3. Extract it and run `Install.cmd`.

</details>

### Either way

Every route ends at the same installation, by default in `%USERPROFILE%\.agent-auto-resume`
(launching `AgentAutoResumeSettings.exe`). Running any of them again upgrades or repairs it, and
keeps both your settings and anything already waiting to resume.

### Build from source (Windows)

To compile the C# Dashboard & MCP executables (using Windows' built-in .NET Framework 4 `csc.exe`)
and build the `1.1.4` release archive + setup installer from a source checkout (with `Python 3.13`
or newer):

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\build\make_gui.ps1
python build/make_release.py --output build/dist/1.1.4
```

See [PROJECT_STATUS.md](PROJECT_STATUS.md) and [docs/VERIFY.md](https://github.com/ZhangShuo-Master/Agent-auto-resume-windows/blob/main/docs/VERIFY.md)
for the verification gates (`make_setup.py --check`, `edition_audit.py`, `legacy_bootstraps.py`, and
`smoke_archive.py`).

## First steps

- There is nothing required to configure: both **Codex** and **Google Antigravity** monitoring are
  enabled with recommended defaults from the start.
- When a task stops, a notification names it, as a card beside the notification area (or Windows'
  own notification where a card must not show). Doing nothing resumes it,
  **Don't resume** cancels only that one, and **Open Dashboard** shows what is waiting.
- The notification-area icon shows what the watcher is doing; click it to see what is waiting or
  to pause recovery.
- Open **Start Menu → Agent Auto Resume** to view **Overview** (Codex & Antigravity engines side by
  side), inspect **Diagnostics** (including the 8-check **Antigravity compatibility** card), or
  customize **Monitored agents**, **Codex / Antigravity homes**, **Engine executables** (`codex.exe`
  / `agy.exe`), and **Advanced features** in **Settings**. You can also ask Codex: "show auto
  resume status", "show pending auto resumes", "open auto resume settings", or "turn auto resume
  off".

## What it looks like

The status light breathes wherever it is shown - on the card, in the Dashboard, in the panel inside
Codex and on the notification-area icon - and the pictures below breathe with it.

<p align="center">
<img src="docs/images/notification-card-motion.png" alt="The notification card as the product shows it, drawn by its own code from sample data: example-project, Codex usage limit reached, this task will resume at 08:42; it stands above the right end of a taskbar, drawn plainly, over the product's icon in its notification area, breathing as the watcher does; the card fades out and, a moment later, rises in again from just above the taskbar" width="388" align="bottom">
<img src="docs/images/tray-popup-motion.png" alt="The right end of a taskbar, drawn plainly, with the product's icon in its notification area, and what it opens, drawn by the product's own code from sample data: a mouse pointer comes to the icon and rests on it, and the icon's hover card appears, waiting with the next check in a minute and a half; a click, with a ring where it lands, takes the card away and opens the popup above the taskbar: waiting, with two waiting tasks, each with its kind of interruption, when it is next checked and its Auto-resume switch, and Pause recovery and Open Dashboard buttons; its status light breathes; the pointer turns the first task's Auto-resume switch off and on again, then the second's, then clicks on the taskbar elsewhere, which closes the popup, and leaves" width="360" align="bottom"><br>
<sub>Left: the notification card, as the product draws it · right: what opens when you click the notification-area icon</sub>
</p>

<details>
<summary><b>The Dashboard and the icon, still</b></summary>

<p align="center">
<img src="docs/images/notification-card.png" alt="The notification card in the light theme: Agent Auto Resume with a cyan status light and a Usage limit chip, the task example-project, the line Codex usage limit reached. This task will resume at 08:42., the conversation's exact identifier, and the buttons Don't resume and Open Dashboard" width="388">
</p>

The Dashboard from the Start Menu, drawn from synthetic sample data (the conversations in these
pictures are examples, not anybody's work):

<img src="docs/images/dashboard-overview.png" alt="The Agent Auto Resume Dashboard overview: automatic recovery on, the watcher running and the Codex engine compatible, two recoveries waiting with the next check in a minute and a half, the last seven days' interruptions, continuations sent, recoveries and success rate, and the four most recently finished recoveries" width="680">

<img src="docs/images/dashboard-pending.png" alt="The Pending page of the Dashboard: two conversations waiting, one for the usage reset and one with a retry scheduled, each with a state chip and an Auto-resume switch, the Why it is waiting checklist for the selected task, and Retry now, Cancel, Timeline, Turn off for this conversation and Cancel all buttons" width="680">

<img src="docs/images/settings-window.png" alt="The Continuation message section of the Dashboard's Settings page: the continuation language, the four message styles with Standard selected, and a Preview of the message sent for a usage limit" width="680">

The panel inside Codex (folded here, it is used less than the Dashboard), rendered from the exact resource the plugin serves, not a photograph of the Codex window:

<img src="docs/images/settings-panel.png" alt="The Agent Auto Resume panel: a status card saying two recoveries are waiting, the two waiting conversations each with an Auto-resume switch, the interface language, the recovered failure categories, Limits and Notifications folded away, the continuation language and message style, and a Preview of the Standard message for a usage limit" width="388">

The notification-area icon, moving:

<img src="docs/images/icon-motion.png" alt="The notification-area icon's motion, drawn from the icon's own frames, on a light taskbar. From the left: watching, whose bright head breathes and then sweeps clockwise along the ring's white stroke and back, at full brightness; recovering, sweeping out and back all the time; needing attention, amber, breathing slowly in its place; failed, red, sweeping out and back twice as quickly as recovering and blinking as it goes; paused, grey and still" width="360">

</details>

[The full guide](https://github.com/ZhangShuo-Master/Agent-auto-resume-windows/blob/main/docs/GUIDE.md#what-it-looks-like) shows every part in every theme and language.

## Please read this limitation first

- **OpenAI Codex**: this tool can only auto-resume a thread that the Windows ChatGPT/Codex desktop
  app **currently has loaded**. After the app restarts, a thread is `notLoaded`, and there is no
  verified, supported way to wake an unloaded thread programmatically. Codex may still deliver such
  a message later, when the thread next loads. So by default this tool queues only for a thread it
  has just confirmed is loaded, and an unloaded thread is resumed **only after you open that
  conversation in the app yourself**. It will not use GUI automation, will not force the
  conversation open, and will not queue a message on the off chance.
  [The full guide](https://github.com/ZhangShuo-Master/Agent-auto-resume-windows/blob/main/docs/GUIDE.md#please-read-this-limitation-first)
  has the measurement behind it. With the corresponding optional capability enabled under
  **Advanced features**, Agent Auto Resume can run that turn itself while the Codex app is closed,
  or leave the continuation in Codex's queue for when you open the conversation — both described in
  [docs/EDITIONS.md](https://github.com/ZhangShuo-Master/Agent-auto-resume-windows/blob/main/docs/EDITIONS.md#run-a-conversation-here-while-codex-is-closed).
- **Google Antigravity**: Desktop IDE (`antigravity`) recovery can only deliver when a single
  verified live `language_server` is paired on loopback `127.0.0.1`, the trajectory is idle, and
  no foreign `presence/<uuid>.lock` or foreign queued step holds it. CLI / ACP conversations
  (`antigravity-cli`) can resume either through a paired daemon or non-interactively via exact
  UUID `agy.exe --resume=<uuid> --print=...` while idle and unlocked. When Antigravity is busy,
  locked by another session, or Desktop IDE is closed without CLI fallback, Agent Auto Resume keeps
  the recovery safely waiting rather than starting GUI automation.

## Safety and privacy

Agent Auto Resume resumes only the exact conversation that stopped, by its UUID, and only for a
failure it can name; anything unclassified is left alone, and whenever it cannot be sure, it waits
rather than sends. It reads Codex's own state read-only and never resends a message that may
already have been delivered. For Google Antigravity, it uses read-only SQLite connections (`?mode=ro`),
a bounded protobuf decoder that never returns user prompt text, Win32 TCP listener ownership checks,
and strictly loopback-only (`127.0.0.1`) Connect RPC calls to a closed 5-method allowlist.

The default watcher has no outbound internet network code of its own and sends nothing to this
project: Codex usage checks and resumed turns go to OpenAI through Codex, Antigravity IPC stays on
local loopback `127.0.0.1`, setting it up from Codex downloads the release from GitHub, and optional
external notification channels in **Advanced features** are off by default. [PRIVACY.md](docs/PRIVACY.md)
says what is read, stored and sent, and [SECURITY.md](docs/SECURITY.md) gives the threat model and
how to report a vulnerability.

## Requirements

- Windows 10/11 (x64), with at least one supported agent installed and running:
  - the official Windows ChatGPT/Codex desktop app (or Codex CLI), and/or
  - Google Antigravity Desktop IDE (`%USERPROFILE%\.gemini\antigravity`) or `agy` CLI (`%USERPROFILE%\.gemini\antigravity-cli`).
- No Python needed for the setup program or release archive; the installation brings its own runtime.
  Python 3.13 or newer (plus Windows .NET Framework 4 `csc.exe` for rebuilding the GUI) is needed
  only to run or build from a source checkout.

## Uninstall

Remove it from Windows **Settings > Apps**, run the setup program again and choose **Remove**, run
`Uninstall.cmd` from a release archive, or ask Codex to uninstall auto resume. By default your
settings and pending recoveries are kept, so reinstalling picks them up; `Uninstall.cmd -Purge`
deletes them too. It removes only what it can prove is its own: directories it can show it owns (by
its provenance marker), and Windows registrations that belong to this installation (preserving the
shared `%LOCALAPPDATA%\codex-auto-resume\homes` lock directory used for safe coexistence with Codex
Auto Resume).

## Learn more

| | |
| --- | --- |
| **[The full guide](https://github.com/ZhangShuo-Master/Agent-auto-resume-windows/blob/main/docs/GUIDE.md)** | Everything above in full, and every setting, the notification, the command line, the safety model, privacy and testing. |
| [PROJECT_STATUS.md](PROJECT_STATUS.md) | 1.1.4 single-package build instructions, coexistence verification, and dual-agent implementation milestones. |
| [docs/ANTIGRAVITY_INTEGRATION_DESIGN.md](https://github.com/ZhangShuo-Master/Agent-auto-resume-windows/blob/main/docs/ANTIGRAVITY_INTEGRATION_DESIGN.md) | Antigravity SQLite/protobuf schema, loopback pairing, quota resolution, and readiness contracts. |
| [docs/VERIFY.md](https://github.com/ZhangShuo-Master/Agent-auto-resume-windows/blob/main/docs/VERIFY.md) | How to check a downloaded archive is the one this project published, and how to rebuild a release. |
| [docs/FEATURE_MATRIX.md](https://github.com/ZhangShuo-Master/Agent-auto-resume-windows/blob/main/docs/FEATURE_MATRIX.md) | Every capability this product claims, beside the evidence it has actually earned. |
| [docs/PLUGIN.md](https://github.com/ZhangShuo-Master/Agent-auto-resume-windows/blob/main/docs/PLUGIN.md) | The Codex plugin layer: what setup fetches and checks, updates and removal. |
| [docs/COMPARISON.md](https://github.com/ZhangShuo-Master/Agent-auto-resume-windows/blob/main/docs/COMPARISON.md) | Other projects in this space, and what each does better than this one. |
| [docs/ROADMAP.md](https://github.com/ZhangShuo-Master/Agent-auto-resume-windows/blob/main/docs/ROADMAP.md) | Where the project is heading, release by release: a planned direction, not a promise. |
| [docs/EDITIONS.md](docs/EDITIONS.md) | Optional capabilities bundled in 1.1.4, their effects, and how to enable and disable them. |
| [docs/STANDARDS.md](https://github.com/ZhangShuo-Master/Agent-auto-resume-windows/blob/main/docs/STANDARDS.md) | Every rule the product keeps, by id, with how each is held and the tests that hold it. |
| [PRIVACY.md](docs/PRIVACY.md) | What is read, what is stored, and what is sent anywhere. |
| [SECURITY.md](docs/SECURITY.md) | The threat model and how to report a vulnerability. |
| [SUPPORT.md](docs/SUPPORT.md) | Where to report each kind of problem, and what not to paste into a public issue. |
| [CONTRIBUTING.md](docs/CONTRIBUTING.md) | Tests, the release build, and the safety properties a change has to keep. |
| [CHANGELOG.md](docs/CHANGELOG.md) | What each release changed. |
| [CONTRIBUTORS.md](docs/CONTRIBUTORS.md) | Who built it, the tools that helped, and the people who reported, suggested and tested. |
| [codex-compat-reporter](https://github.com/songyb111-gachon/codex-compat-reporter) | A separate tool you can run to report how this product behaved on your machine, with your Codex version. It writes one file of counts, states and times - no conversation text, no identifiers, no paths - which you read before you send it. Such a report is counted under **Reported**, a grade of its own that never raises a version to verified or checked. |

## Credits and license

Agent Auto Resume is maintained by **ZhangShuo-Master**. It derives from Codex Auto Resume, built by **songyb111-gachon** with the assistance of two AI development tools, OpenAI Codex and
Anthropic Claude Code; [CONTRIBUTORS.md](docs/CONTRIBUTORS.md) has the full breakdown. Thanks to everyone who
reported a problem, suggested a feature, tested a fix or sent one - [@cervinho](https://github.com/cervinho), [@barkshah2002-pixel](https://github.com/barkshah2002-pixel), [@ZionZhang42](https://github.com/ZionZhang42), [@aca22jy](https://github.com/aca22jy), [@Hunweibyn](https://github.com/Hunweibyn), [@TheEleage](https://github.com/TheEleage), [@Zephreo](https://github.com/Zephreo), [@Kdevaulo](https://github.com/Kdevaulo), [@weng-wen-jun](https://github.com/weng-wen-jun), [@kano0222](https://github.com/kano0222), [@CuuuuteBrainGoo](https://github.com/CuuuuteBrainGoo), [@Chen017](https://github.com/Chen017), [@Amin-Tgz](https://github.com/Amin-Tgz), [@7Magicbunny](https://github.com/7Magicbunny) and [@a115599663322](https://github.com/a115599663322), [@harshespop](https://github.com/harshespop) among them;
[CONTRIBUTORS.md](docs/CONTRIBUTORS.md) says what each of them helped with, and the [changelog](docs/CHANGELOG.md)
names them beside the changes it led to.

MIT. See [LICENSE](LICENSE).
