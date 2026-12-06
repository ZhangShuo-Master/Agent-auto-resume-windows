# Project Progress Tracker (`Agent-auto-resume-windows`)

> Maintained throughout the expansion of `songyb111-gachon/codex-auto-resume-windows` (`v0.6.26`, commit `b919fb759`) to monitor and auto-resume both **Codex** and **Google Antigravity** (Desktop IDE + CLI) on Windows while preserving existing user interaction flows.

- **Workspace**: `D:\A_User\Github_project\Agent-auto-resume-windows`
- **Upstream Baseline**: `songyb111-gachon/codex-auto-resume-windows` (`main` @ `b919fb759`, v0.6.26)
- **Last Updated**: `2026-12-06`

---

## 1.1.4 单一发行包（2026-12-06）

Agent Auto Resume **1.1.4** 完成 CI 矩阵可靠性、RTL 布局镜像、安装身份严格校验、测试隔离对齐及可复现打包重构，并已由 GitHub Actions `release` 工作流完成构筑、溯源证明与正式发布：

1. **主要修复与发布前闭环**：
   - **6+ 项 GitHub Actions CI 矩阵修复**：补齐 `tests/test_privacy_claims.py` 历史版本记录、`tests/test_released_calls.py` `released.package(TAG)` 守卫、`docs/ROADMAP.md` 版本状态、`tests/test_edition_window.py` 统一单包构建校验、`tests/test_gui_v0624_opening618.py` 卡片高限至 `most + comfort` 后的边界测量、`tests/test_gui_v0624_day_header.py` 活动页与 `status` 应答隔离，以及 `tests/test_installer_started_again.py` 22 份按字母排序词典键序校验（保留存在/翻译/占位符/韩语用词核验）。
   - **安装身份严格 JSON/UTF-8 校验与安全/文档治理**：`gui/ProductIdentity.cs` 使用递归下降 JSON 解析器、显式 4 位 ASCII 十六进制转义校验 `TryReadHex4` 与严格 `new UTF8Encoding(false, true)` 解码（拒绝含空白 `\uXXXX`、无效 UTF-8 字节、UTF-16 BOM 与双 UTF-8 BOM），并在 `tests/test_hook_launcher.py` 补充回归断言；恢复 `test_social_motion.TheCommittedMotion` 默认执行，保留 24 px 以下自定义图标像素，对齐 `test_downgrade.PickerFloorTests` 与中文 README / `docs/GUIDE.md` 链接、清理 `PROJECT_STATUS.md` 仓库卫生并通过 `.gitattributes` CRLF 全量归一化实现洁净检出逐字节复现。
2. **CI 与自动发布工作流全绿验证**：
   - `origin/main` @ `5781e4a386847c97d52ac39ef6df53288eaa34e2`：`tests` 工作流 Run `47606093518` **30/30 有效作业全通过**（1 项预期 `main-tree` 跳过，0 失败）。
   - Tag `v1.1.4` @ `5781e4a38`：`release` 工作流 Run `47621087921` **8/8 作业全通过**（`test` 1–6、`build`、`publish` 含构建溯源证明均 `success`）。
3. **GitHub Release `v1.1.4` 已发布并公网校验通过**（Release ID `470999275`，Tag `v1.1.4` @ `5781e4a38`，`latest`）：
   - Release 页面：`https://github.com/ZhangShuo-Master/Agent-auto-resume-windows/releases/tag/v1.1.4`
   - `AgentAutoResume-v1.1.4-win-x64.zip`：`17,316,353` bytes，SHA-256 `ae05339e929d64cae04f2a16af5e6b5bb52c12592bf6ed124642884db03ecca6`（已回填至 `scripts/release.json`）
   - `AgentAutoResume-Setup-v1.1.4.exe`：`18,137,088` bytes，SHA-256 `4de6f1265c309df653580c23065949d097115d29417cc8e18a8b77075f496c9c`
   - 匿名公网 HTTPS 下载、`.sha256` 校验、`releases/latest` 重定向、`raw.githubusercontent.com` 与 `bootstrap.ps1 -CheckOnly` 全部验证通过。

### Codex v1.1.4 最终签收结果（APPROVE）

- **Run ID**: `run_07c5d45f9413`
- **Task ID**: `task_5443a4b87578`
- **Dispatch ID**: `ctx_01961151c9c2`
- **审阅结论**：**APPROVE**（Critical / High / Medium / Low 遗留项均为 **0**；报告 `orca-v114-final-review-zh.md`）
- **核验证据**：
  - 独立复核 `3e0437328..5781e4a38` 与 `22399d871..5781e4a38`，验证 CI Run `47606093518`（30/30 `success`）、洁净工作树（`w/lf=0, w/mixed=0`）、洁净克隆逐字节可复现与全部 4 项发布门禁退出 0；
  - `ProductIdentity` 独立 C# 探针 40/40 用例 0 失败（`Cases: 40; expectation failures: 0`），`test_installer_started_again` 16/16、`test_hook_launcher` 与 `test_consumer_fields` 20/20、`test_korean` 33 项（14 跳过）、`test_repo_hygiene` 7/7、`test_social_motion` 21/21、`test_plugin` 89/89 及 Codex/Antigravity/HomeLock/50 项可选功能核心回归全部通过。

---

## 1.1.3 单一发行包（2026-12-04）

Agent Auto Resume **1.1.3** 修复 Codex `v1.1.2` 复审指出的唯一遗留 `[Medium]` 项（全局暂停状态下托盘图标/tooltip 与桌面端告警优先级对齐）：

1. **全局暂停（`enabled=false`）托盘图标与 tooltip 优先级对齐**：`src/codex_auto_resume/ui/popup/model.py`（`snapshot_activity`）将 `blocked` 上移至与 `held`、`unconfirmed` 同级（位于 `enabled=false` 之前，同时保留 `unmatched` 在 `enabled=false` 之后以符合 `domain/public.py` 语义）；`src/codex_auto_resume/ui/tray/words.py`（`tooltip_parts`）在 `enabled=false` 分支下存在 `held` 或 `blocked` 时先输出 `activity.attention`，再输出 `tray.paused`。
2. **回归测试与验证**：`tests/data/light_states.json`、`tests/test_status_light_states.py`、`tests/test_antigravity_runtime.py` 与 `tests/test_privacy_claims.py` 补齐 `enabled=false` + `agents_enabled=false` 下 `held`/`blocked`/`unmatched`/干净状态回归测试；`build/l10n.py check`、`scripts/test_parts.py --check`、核心单元与跨界面回归套件 491 项（1 项仅 dev 韩文 changelog 用例按预期跳过）与 `tests.test_plugin` 全部通过；`make_gui.ps1`、`make_release.py --output build/dist/1.1.3` 及全部 4 项发布门禁（`make_setup.py --check`、`edition_audit.py`、`legacy_bootstraps.py`、`smoke_archive.py`）全部通过。
3. **GitHub Release `v1.1.3` 已发布并公网校验通过**（Release ID `469202523`，Tag `v1.1.3` @ `89b70e92d`，`latest`）：
   - Release 页面：`https://github.com/ZhangShuo-Master/Agent-auto-resume-windows/releases/tag/v1.1.3`
   - `AgentAutoResume-v1.1.3-win-x64.zip`：`17,024,301` bytes，SHA-256 `3bb5e86d7a726fea148bfeef4c5862c36d9944f63bf93062c87cadfa44dfc099`（已回填至 `scripts/release.json`）
   - `AgentAutoResume-Setup-v1.1.3.exe`：`17,845,248` bytes，SHA-256 `fd1c28ce99df9ea503e650a77fb5bdabe5b6347b3341c2fd0717693f5602e57d`
   - 匿名公网 HTTPS 下载、`.sha256` 校验、`releases/latest` 重定向、`raw.githubusercontent.com` 与 `bootstrap.ps1 -CheckOnly` 全部验证通过。

### Codex v1.1.3 最终签收结果（APPROVE）

- **Run ID**: `run_07c5d45f9413`
- **Task ID**: `task_5e72fa0ce978`
- **Dispatch ID**: `ctx_8ab31e005ba7`
- **审阅结论**：**APPROVE**（Critical / High / Medium / Low 均 **0** 项）
- **核验证据**：
  - 256/256 组跨界面 8 布尔维度状态矩阵全通过（覆盖 `enabled=false` + `agents_enabled=false` 下 `held`/`blocked`/`unmatched`/干净/`failure_unseen`/`unconfirmed_unseen` 在 Dashboard、Taskbar、托盘图标/tooltip、托盘弹窗及 Codex MCP 面板的一致表现）；
  - `build/l10n.py check` 与 `scripts/test_parts.py --check`（8,772 + 3,462 条索引）全通过，指定回归测试套件运行 506 项，**505 通过、1 跳过（dev 分支韩文 changelog）、0 失败**；
  - GitHub Release `v1.1.3`（Release ID `469202523`、Tag `v1.1.3` @ `89b70e92d`、`origin/main` @ `4c4ee2652`）4 个公网资产与 SHA-256、本地 [build/dist/AgentAutoResume](build/dist/AgentAutoResume) 515/515 `payload/` 文件、隔离 `bootstrap.ps1 -CheckOnly`（`update: current 1.1.3`）与 `controlcli status` 全部逐字节核验一致。

## 1.1.2 单一发行包（2026-12-04）

Agent Auto Resume **1.1.2** 依据 Codex 独立代码审查意见修复全部 6 项边缘状态与交互细节，并补齐自动化回归测试：

1. **设置页保存竞态与部分成功反馈（High / Medium）**：`gui/SettingsPage.cs` 在进入异步 `update` 前冻结 `watcherTouched`，外部在保存窗口期间停止或启动监视程序且用户未改动 `__watcher` 开关时不误触发相反的启动/停止操作；当普通设置已保存但 `start-watcher` / `stop-watcher` 失败时，以 `settings.watcher_start_failed` / `settings.watcher_stop_failed`（并用 `Report(stopped)` 替代 `SaveFailed`）明确区分“普通设置已写入，监视程序操作失败可重试”。
2. **设置页停留同步（Medium）**：`gui/DashboardActions.cs` 的 `RefreshFailure()` 在不干扰已修改项（保持未保存 `__watcher` 移动）前提下调用 `KnowWatcher(status, null)`，使停留在设置页时仍能同步外部托盘停/启带来的监视程序开关状态与代理子开关启用态。
3. **跨界面状态优先级与无代理文案收敛（Medium × 2）**：`src/codex_auto_resume/ui/popup/model.py`（`snapshot_activity` 与 `view_model`）、`src/codex_auto_resume/ui/tray/words.py`（`tooltip_parts`）及 `src/codex_auto_resume/mcp/assets/panel.js`（`renderRecovery`）统一在 `agents_enabled=false` 下先判定 `held` / `unmatched` / `blocked` 等需人工介入原因，其次呈现无代理暂停状态；托盘弹窗在无启用代理时使用 `tray.no_agents` 并抑制 `observe_only` 提示，MCP 恢复卡片同步提示 `status.recovery_no_agents`。
4. **RTL 语言概览页停机按钮间距与审计覆盖（Low）**：`gui/DashboardPages.cs` 移除 `overviewStopButton.Margin` 的重复 `Mirror.Sides` 翻转，确保阿拉伯语（`ar`）与希伯来语（`he`）和 LTR 语言同样保持 12 px 水平间距，并在 `gui/WindowAudit.cs` 新增 `AuditOverviewStop` 纳入 `AuditState`、`AuditShortest` 与 `AuditPins` 审计。
5. **验证与 1.1.2 发布门禁**：`build/l10n.py check` 与 `scripts/test_parts.py --check` 通过；定向测试 483 项 + 22 项 + 61 项 + 136 项全部通过（含真窗口保存竞态、RTL 12 px 几何实测、托盘/MCP 优先级矩阵），定向 `LayoutAudit` / RTL `MirrorAudit` / `LIFTS` 全部通过；`make_gui.ps1`、`make_release.py --output build/dist/1.1.2` 及全部 4 项发布门禁（`make_setup.py --check`、`edition_audit.py`、`legacy_bootstraps.py`、`smoke_archive.py`）全部通过。
6. **GitHub Release `v1.1.2` 已发布并公网校验通过**（Release ID `469187465`，Tag `v1.1.2` @ `2aa0be1fe`，`latest`）：
   - Release 页面：`https://github.com/ZhangShuo-Master/Agent-auto-resume-windows/releases/tag/v1.1.2`
   - `AgentAutoResume-v1.1.2-win-x64.zip`：`17,023,207` bytes，SHA-256 `4ac2f55401e1cf34d37903f787a430528def044b2d66edd5456de85bcf489903`（已回填至 `scripts/release.json`）
   - `AgentAutoResume-Setup-v1.1.2.exe`：`17,844,224` bytes，SHA-256 `b492a5b287f493dca37909d5c039837d59d36b550e13dbe95e8f692d248a7fe4`
   - 匿名公网 HTTPS 下载、`.sha256` 校验、`releases/latest` 重定向、`raw.githubusercontent.com` 与 `bootstrap.ps1 -CheckOnly` 全部验证通过。

## 1.1.1 单一发行包（2026-12-04）

Agent Auto Resume **1.1.1** 修复「受监控代理全关时仍显示正在监视中断」的矛盾状态，并补齐设置页总开关与概览页快速停机控制：

1. **设置页「监视程序」总开关（`__watcher`）**：位于「设置 → 自动恢复 → 受监控代理」顶部，优先级高于下方 `Codex` 与 `Antigravity` 开关；关闭监视程序总开关时自动禁用下方单代理开关并在保存时停止后台监视程序，开启后启用单代理开关并在保存时启动监视程序。
2. **概览页直接「停止监视程序」控制**：在「概览 → 当前」卡片中于 `暂停恢复` / `继续恢复` 右侧新增 `停止监视程序` 按钮（间距取 `LeadGap` 即 12 px 以避开按钮阴影环带与 RTL 布局边界；当监视程序未运行时由 `启动监视程序` 独占底部左侧位置）。
3. **无受监控代理状态一致性**：当监视程序运行且 `自动恢复` 为开启但 `codex_enabled=false` 且 `antigravity_enabled=false` 时，`control/watcher.py` 返回 `agents_enabled=false`，`runtime/loop.py` 记入空闲日志，`Dashboard` / 任务栏图标 / 托盘弹窗与提示 / Codex MCP 面板统一展现 `paused` 与明确提示（`未启用任何受监控代理` / `No monitored agents enabled`），不再亮青灯或显示「正在监视中断」。
4. **验证与 1.1.1 发布门禁**：22 种语言词条与 basis 全通过（`build/l10n.py check`）；`scripts/test_parts.py --check` 通过；核心与 GUI 行为/一致/文档测试 453 + 136 + 42 项（及定向多语言布局与阴影/焦点环审计 `en`/`zh-CN`/`fr`/`de`/`hu`/`ar`）全部通过；`make_gui.ps1`、`make_release.py --output build/dist/1.1.1` 及全部 4 项发布门禁（`make_setup.py --check`、`edition_audit.py`、`legacy_bootstraps.py`、`smoke_archive.py`）全部通过。
5. **GitHub Release `v1.1.1` 已发布并公网校验通过**（Release ID `469124891`，Tag `v1.1.1` @ `565dac741`，`latest`）：
   - Release 页面：`https://github.com/ZhangShuo-Master/Agent-auto-resume-windows/releases/tag/v1.1.1`
   - `AgentAutoResume-v1.1.1-win-x64.zip`：`17,020,631` bytes，SHA-256 `e7dd4f02071dd0ca870bdd09510e6d43f3e29f8c0d3e69e16894fd45deff43b7`（已回填至 `scripts/release.json`）
   - `AgentAutoResume-Setup-v1.1.1.exe`：`17,841,664` bytes，SHA-256 `02cca4d7e4a167101dedcd3aee10c2470fb81995c8f1932847a0f4d36b70f9d2`
   - 匿名公网 HTTPS 下载、`.sha256` 校验与 `releases/latest` 重定向全部通过。

## 1.1.0 单一发行包（2026-12-04）

Agent Auto Resume **1.1.0** 补齐 Google Antigravity CLI/ACP 全链路自动续跑与主动用量监控：

1. **Antigravity CLI / ACP 自动续跑**：新增 `src/codex_auto_resume/antigravity/cli_delivery.py` 与 `AntigravityBackend` CLI/ACP 安全回退链路，使 `%USERPROFILE%\.gemini\antigravity-cli`（例如通过 Orca 运行 `agy.exe acp` 或 `agy` CLI 且无 `daemon/hub_*.json` 时）在通过存在锁、无排队输入、`inProgress` 检查与 `launch_guard` 同意门禁后，非阻塞通过 `agy.exe --resume=<uuid> --disable-slash-commands --output-format=json --print=...` 续跑并追踪收敛至 `recovered`。
2. **Usage Meter 主动监测 Antigravity 配额**：新增 `advanced/src/codex_auto_resume_advanced/state/agmeter.py`（严格 B10 纯数值允许列表 sidecar `antigravity-meter.json`，与 Codex `advanced.sqlite` v9 隔离），扩展 `UsageMeter` / `surfaces.meter_view` / 托盘文案与 `near_limit` 通知，并支持在 Codex 关闭或 `codex_enabled=false` 时仍独立通过 `WatchLoop._tick_plug_without_codex` 定时轮询并提醒，互不误触 Codex 停机/收尾规则。
3. **验证与 1.1.0 发布构建门禁**：核心与不变量测试 272 项全通过，高级用例 139 项全通过，`scripts/test_parts.py --check` / `build/l10n.py check` / `git diff --check` 全通过；重新执行 `make_gui.ps1`、`make_release.py --output build/dist/1.1.0` 及全部 4 项发布门禁。
4. **GitHub Release `v1.1.0` 已发布并公网校验通过**（Release ID `469064057`，Tag `v1.1.0` @ `c44a7cba06e08df5a1f07d6f6606880fb0eb9076`，`latest`）：
   - Release 页面：`https://github.com/ZhangShuo-Master/Agent-auto-resume-windows/releases/tag/v1.1.0`
   - `AgentAutoResume-v1.1.0-win-x64.zip`：`17,013,306` bytes，SHA-256 `f23da702c4f8306375edd8fe60b2ec76fd358648183f1106036bb29ca29697df`（已回填至 `scripts/release.json`）
   - `AgentAutoResume-Setup-v1.1.0.exe`：`17,833,984` bytes，SHA-256 `fe68826f575b2b4394002027e8ac31638c9704142aa0fd6df2e563b08443f0c3`
   - 匿名公网 HTTPS 下载、`.sha256` 伴随校验、`releases/latest` 重定向及下载压缩包 `smoke_archive.py` 全部通过。

## 1.0.0 单一发行包（2026-12-04）

Agent Auto Resume 的第一个独立版本为 **1.0.0**。每个版本只构建一次，同时包含 Codex、Antigravity 和可选高级功能。全新安装时所有高级功能默认关闭，可在“高级功能”页逐项启用。同一安装的后续更新保留用户选择。

1. 在 `.codex-plugin/plugin.json` 维护应用版本，同步更新 `docs/CHANGELOG.md`。
2. 在仓库根目录执行以下 PowerShell 命令。安装器内嵌同一份 ZIP。两个文件各有 SHA-256 校验文件。

```powershell
./build/make_gui.ps1
python build/make_release.py --output build/dist/1.0.0
python build/make_setup.py --check --dist build/dist/1.0.0
python build/edition_audit.py --dist build/dist/1.0.0
python build/legacy_bootstraps.py --dist build/dist/1.0.0
python build/smoke_archive.py build/dist/1.0.0/AgentAutoResume-v1.0.0-win-x64.zip 1.0.0
```

3. 从本项目旧的 0.6.26 开发包升级时，运行 1.0.0 安装器一次。开发包的更新器仍按原来的两个文件名及内容规则检查下载。今后的更新只通过本仓库的同一发行包分发。
4. 正式发布时使用与清单一致的标签，并在发布后从 GitHub 下载的 ZIP 取得校验值写入 `scripts/release.json`。本地打包与发布到 GitHub 是单独的步骤。

## 独立应用与 0.6.26 开发阶段的维护记录

- 项目发布仓库为 [ZhangShuo-Master/Agent-auto-resume-windows](https://github.com/ZhangShuo-Master/Agent-auto-resume-windows)。本地 `origin` 指向此仓库，该工作区仅配置此远端。继承的版本基线为 0.6.26，发布者负责创建本项目的标签、安装包和校验值。原项目的发布哈希不适用于本项目。
- Windows 窗口身份为 `AgentAutoResume.Settings`，通知身份为 `AgentAutoResume.Watcher`，登录启动项和标准版卸载项为 `AgentAutoResume`，通知协议为 `agent-auto-resume:`，安装锁为 `Local\AgentAutoResume.Install`。
- 默认安装目录为 `%USERPROFILE%\.agent-auto-resume`。设置、恢复队列和日志属于此目录。主程序为 `AgentAutoResumeSettings.exe`。命令行和安装脚本使用 `AGENT_AUTO_RESUME_*` 环境变量，自定义安装位置时检查安装标记、插件清单和运行记录。原应用的目录、注册表项、快捷方式及队列不参与迁移。
- 插件和 MCP 服务使用 `agent-auto-resume`。内部 Python 包名 `codex_auto_resume` 仍然保留，以确保源代码导入和嵌入式 Python 启动入口兼容。
- 唯一有意共享的恢复互斥目录为 `%LOCALAPPDATA%\codex-auto-resume\homes`。原应用和本项目对同一个 Codex 数据目录使用相同的路径锁和文件身份锁，从而避免重复发送。卸载 Agent 时应保留这个共享目录。
- 图标母版为 `assets/agent-auto-resume.png`。依次运行 `python assets/make_icon.py` 和 `python build/make_brand.py`，再编译 GUI。窗口、任务栏、托盘、安装器和插件使用同一图案。运行状态通过图案中的金色指示灯表现。

### 启动入口和仓库隔离（2026-12-04）

后台启动器依次检查安装目录、Agent 插件缓存和记录的代码目录。每个候选目录都必须有可读的 `.codex-plugin/plugin.json`，顶层 `name` 必须是 `agent-auto-resume`。已存在的应用目录身份不符时，启动立即结束。MCP 和高级版 Stop hook 入口也在选择或启动 Python 前验证同一身份。两个版本的发行包、更新检查和兼容性数据都使用本项目的 GitHub 地址。

历史版本说明在本项目内归档；原作者和许可证信息保留。历史签名证据里的证书标识按原样保存，不参与下载或更新。两个程序仍通过同一个 Codex 数据目录的锁避免重复续跑。

### 共存验证

标准版与高级版均已编译并生成独立命名的 ZIP 和安装器。标准版在临时用户目录和私有注册表中完成安装、重复安装、查询、卸载及重复卸载；检查了开始菜单、通知协议、通知身份和可执行文件版本资源。测试前后的真实 Windows 注册信息相同。

本机已安装的原版模块在临时目录中先取得测试用 Codex home 的锁。Agent 随后获得 `home_lock_busy`，原版释放后 Agent 才能取得锁。原版实际安装目录也被 Agent 的归属检查识别为外部应用。验证未使用真实会话触发续跑。

## Overall Milestones

| Phase | Deliverable / Goal | Status | Notes |
| --- | --- | --- | --- |
| 1. Baseline & Local Environment Inspection | Clone repo cleanly; inspect Antigravity local paths/APIs; run baseline tests (`Python 3.13.5`, `.NET Framework 4 csc.exe`) | **Completed** | Baseline clone @ `b919fb759`; `test_engine`, `test_store`, `test_structural_invariants`, `test_codex_schema`, `test_privacy_claims` passed (222 tests in 71.011s) |
| 2. Upstream Project Summary & Tracker | Generate [`docs/UPSTREAM_PROJECT_SUMMARY.md`](docs/UPSTREAM_PROJECT_SUMMARY.md) and establish [`PROJECT_STATUS.md`](PROJECT_STATUS.md) | **Completed** | Documents architecture, adapters, engine state machine, IPC/GUI/MCP surfaces, editions, and CI/structural invariants |
| 3. Architecture & Design + Codex Round 1 | Author [`docs/ANTIGRAVITY_INTEGRATION_DESIGN.md`](docs/ANTIGRAVITY_INTEGRATION_DESIGN.md); dispatch Codex Round 1 design review via Orca (`orca orchestration worker-start`) | **Completed** | Codex Round 1 (`task_22a66064aa13` / `ctx_679fcb8f50a7`) completed; P0/P1/P2 design fixes folded into architecture & execution plan |
| 4. Implementation & Surgical Wiring | Build `src/codex_auto_resume/antigravity/` adapter package and wire settings, multi-home runtime loop, control plane, C# Dashboard (`gui/`), 22-locale catalogs, and docs | **Completed** | Implemented `antigravity/` package (`paths`, `protobuf_lite`, `failures`, `history`, `loopback`, `pairing`, `usage`, `transport`), `win/kernel.py:tcp_listener_pid`, `domain/errors.py`, runtime/control/MCP/settings/l10n/docs wiring, plus GUI & loop/stub-home fixes |
| 5. Testing, Structural Audits & Live Smoke Check | Add Antigravity unit/E2E suites (`tests/antigravitysim.py`, `tests/test_antigravity_*.py`), verify upstream CI gates & GUI build (`build/make_gui.ps1`), run read-only check on local `.gemini` homes | **Completed** | All verified suites passed after final edit (81 + 378 + 184 + 91 + 94 tests, 0 failures/skipped), `l10n.py check` & `test_parts.py --check` passed, GUI built, live `agy usage --json` + `.gemini` home probe verified |
| 6. Codex Round 2 Review & Final Sign-off | Dispatch Codex Round 2 independent code & test audit, fix any findings, re-verify after final edits, finalize [`PROJECT_STATUS.md`](PROJECT_STATUS.md) | **Completed** | Codex Round 2 (`task_29b33f52cb08` / `ctx_f3ab393e76d0`, `succeeded`): 0 P0, 5 P1, 5 P2 fixed; 807 post-edit unit/invariant/edition tests passed |

---

## Detailed Checkpoint Log

### 2026-12-03 — Baseline Clone, Antigravity Probe & Test Verification
- Cloned `songyb111-gachon/codex-auto-resume-windows` into `D:\A_User\Github_project\Agent-auto-resume-windows` (`b919fb759`).
- Verified build & runtime toolchain:
  - Python `3.13.5`
  - .NET Framework 4 C# compiler at `C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe`
  - Orca CLI at `D:\A_User\Github_project\Orca\app\resources\bin\orca.exe`
- Verified local Google Antigravity environment (Windows):
  - Antigravity Desktop home: `%USERPROFILE%\.gemini\antigravity` (`Antigravity.exe`, `resources\bin\language_server.exe`)
  - Antigravity CLI/ACP home: `%USERPROFILE%\.gemini\antigravity-cli` (`agy.exe`, verified `1.5.22`)
  - Verified read-only access to `conversation_summaries.db`, `conversations/<uuid>.db` (`steps`, protobuf `error_details`), `brain/<uuid>/.system_generated/logs/transcript.jsonl`, `daemon/hub_*.json`, `presence/*.lock`.
  - Verified `agy.exe usage --json` and LanguageServer Connect RPC HTTP+JSON (`RetrieveUserQuotaSummary`, `GetAllCascadeTrajectories`, `GetStatus`) on loopback `127.0.0.1`.
- Ran baseline unit/invariant verification (`PYTHONPATH=src;tests python -m unittest tests/test_engine.py tests/test_store.py tests/test_structural_invariants.py tests/test_codex_schema.py tests/test_privacy_claims.py`):
  - **222 tests passed in 71.011s** (`OK`).
- Generated [`docs/UPSTREAM_PROJECT_SUMMARY.md`](docs/UPSTREAM_PROJECT_SUMMARY.md) and initialized [`PROJECT_STATUS.md`](PROJECT_STATUS.md).

### 2026-12-03 — Implementation, Structural Audits, GUI Build & Full Verification
- Implemented `src/codex_auto_resume/antigravity/` (`__init__.py`, `paths.py`, `protobuf_lite.py`, `failures.py`, `history.py`, `loopback.py`, `pairing.py`, `usage.py`, `transport.py`) and `win/kernel.py:tcp_listener_pid`, plus shared `domain/errors.py`.
- Wired `settings.py`, `settings_schema.py`, `mcp/{server,tools}.py`, `control/records.py`, `controlcli.py`, `rescan.py`, `checkup.py`, `runtime/{app,homes,loop}.py`, all 22 `locales/*.json` + 21 `build/l10n/*.basis.json`, `README.md`, `docs/PRIVACY.md`, `docs/SECURITY.md`.
- Regenerated wire goldens (`python -X utf8 tests/wiregolden.py --write`: `wrote 11, removed 0 of 74 goldens`), added `tests/antigravitysim.py` & `tests/test_antigravity_{source,pairing,usage,engine_e2e,runtime}.py`, and built C# executables cleanly via `build/make_gui.ps1` (`CodexAutoResumeSettings.exe`, `codex-auto-resume-mcp.exe`).
- Verified live read-only local probe (`agy usage --json` -> `available=True`, 4 buckets `[('premium', 'secondary', 62.41), ('premium', 'primary', 15.79), ('other', 'secondary', 51.86), ('other', 'primary', 0.0)]`, discovered `antigravity` & `antigravity-cli` homes).
- Executed full verification after final code edits (`runtime/loop.py` + `runtime/homes.py` fixes):
  - `test_homes`, `test_cli`, `test_antigravity_{source,pairing,usage,engine_e2e,runtime}`: **81 tests in 17.266s OK**
  - `test_engine`, `test_store`, `test_control`, `test_guiscan`, `test_schema_v5`, `test_checkup`, `test_rescan`: **378 tests in 99.435s OK**
  - `test_layers`, `test_structural_invariants`, `test_privacy_claims`, `test_privacy_bare_hosts`, `test_codex_schema`, `test_no_console_windows`, `test_srcscan`, `test_l10n`, `test_vocabulary`, `test_defaults_golden`, `test_wire_types`, `test_wire_goldens`, `test_consumer_fields`: **184 tests in 109.685s OK**
  - `test_edition`, `test_edition_audit`: **91 tests in 364.835s OK**
  - `test_release_unread_modules`, `test_plugin`: **94 tests in 5.820s OK**
  - `python build/l10n.py check`: `every catalog is complete and current`
  - `python scripts/test_parts.py --check`: `{"ok": true, ...}`

### 2026-12-03 — Codex Round 2 Audit Resolution & Post-Fix Verification
- **Codex Round 2 Audit** (`task_29b33f52cb08` / `ctx_f3ab393e76d0`, `outcome: succeeded`): 0 P0, 5 P1, 5 P2 findings reported.
- **Dispositions & Fixes Implemented**:
  - **P1 #1 (Quota RPC & Per-Pool Scoping)**: Added `cascadeModelConfigData.clientModelConfigs[].quotaInfo` parsing + conservative multi-model bucket aggregation in `antigravity/usage.py`; made absent requested pools fail closed (`available=None`); added `scope_reading()`, `AntigravityBackend.usage_for_thread()`, and thread-aware `Engine.usage(thread_id=None)` scoping in `engine/{freshness,dispatch,resend}.py` without changing Codex backends.
  - **P1 #2, P2 #1, P2 #2 (HTTPS Loopback, Socket Binding & Guard Ordering)**: Added `httpsPort` + client TLS `_localhost_tls_context()` (`CERT_NONE` strictly on `127.0.0.1`) in `antigravity/loopback.py` & `pairing.py`; rejected error `GetStatus` replies and added post-RPC `verify_paired()` re-check; separated `connect_rpc()` before `store.submission_guard()` with pre-guard & in-guard `_verify_target()` checks in `antigravity/transport.py`; updated `tests/test_privacy_claims.py` loopback AST check.
  - **P1 #3 (Receipt & Queue Deletion Ownership)**: `send()` only assigns `queue_id` from a marker-matched queued row (returning `None` instead of stealing a concurrent foreign queued step or fabricating a UUID); `delete_queue()` enforces target verification, marker ownership (`require_our_marker=True`), pre-write re-verification, and SQLite removal check on empty `{}` ACK.
  - **P1 #4 (`AfterWork` Multi-Home Activity)**: Added `_CompositeActivityEngine` and `Homes.afterwork_engine()` in `runtime/homes.py` + `runtime/loop.py` so power actions check activity across all active homes/providers.
  - **P1 #5 (`agy_exe` Diagnostics Redaction)**: Masked `agy_exe` as `"<set>"` alongside `codex_exe` in `diagnostics.py` and allowed `None` reset coercion in `settings.py`.
  - **P2 #3 (`antigravity_enabled=False` Control/Reader Gating)**: Gated tray label attachment (`runtime/app.py`), bridge labels (`controlcli.py`), `checkup.sources_for()`, and `rescan.sources_for()` on `antigravity_enabled`.
  - **P2 #4 (Real Uncheckpointed WAL Test)**: Updated `tests/test_antigravity_source.py` to keep the SQLite WAL writer open (`wal_autocheckpoint=0`) and assert non-empty `-wal` with unchanged main `.db` bytes.
  - **P2 #5 (Scalable `latest_failures` Pre-Filter)**: Added `_db_wal_stamp()` and WAL-aware SQLite `_last_turn_may_be_failed()` cache in `antigravity/history.py` before full protobuf/transcript decoding.
- **Verification Executed After Final Edits** (`$env:PYTHONPATH = "src;tests"`, `$env:CODEX_AUTO_RESUME_LANG = "en"`):
  - `test_antigravity_{source,pairing,usage,engine_e2e,runtime}`, `test_homes`, `test_cli`, `test_diagnostics`: **97 tests in 38.330s OK**
  - `test_engine`, `test_store`, `test_control`, `test_guiscan`, `test_schema_v5`, `test_checkup`, `test_rescan`, `test_release_unread_modules`, `test_plugin`: **472 tests in 112.507s OK**
  - `test_layers`, `test_structural_invariants`, `test_privacy_claims`, `test_privacy_bare_hosts`, `test_codex_schema`, `test_no_console_windows`, `test_srcscan`, `test_l10n`, `test_vocabulary`, `test_defaults_golden`, `test_wire_types`, `test_wire_goldens`, `test_consumer_fields`: **184 tests in 100.027s OK**
  - `test_edition`: **54 tests in 5.937s OK**
  - `python build/l10n.py check`: `every catalog is complete and current`
  - `python scripts/test_parts.py --check`: `{"ok": true, "suites": [{"suite": "tests", "tests": 8879, "files": 578, "same_order": true, "unique": true, "wrong": []}, {"suite": "advanced/tests", "tests": 3456, "files": 281, "same_order": true, "unique": true, "wrong": []}]}`
  - `git diff --check`: exit 0
  - *(Note: `build/make_gui.ps1`, `test_edition_audit` [91 total with `test_edition`], and the live read-only `agy usage --json` / `.gemini` probe passed prior to the Python-only Round 2 fixes; neither `gui/*.cs` nor `advanced/` changed afterward, and live continuation/cancellation mutation on a live Antigravity session was not invoked.)*

### 2026-12-04 — Dual-Agent GUI Parity, Desktop App Bundle & Custom Icon
- **Dual-Agent GUI & Settings Parity (`gui/`, `src/codex_auto_resume/`, 22 `locales/*.json`)**:
  - **Overview (`概览` / `Right now`)**: Split into separate `nowEngine` (`Codex engine`) and `nowAntigravity` (`Antigravity engine`) `Fact` rows in `gui/DashboardPages.cs` + `gui/DashboardData.cs` so both engines display cleanly without truncation or layout-canary regressions.
  - **Diagnostics (`诊断`)**: Added `diagAntigravity` (`Antigravity engine`) to `Health`, added the `Antigravity compatibility` card (`gui/DashboardCompat.cs`) powered by the new read-only `antigravity-status` bridge command (`controlcli.py` + `antigravity/compat.py` + `control/wire.py:AntigravityStatusView`), and fixed `antigravity/compat.py` `_home_state()` (`"waiting"`) and live server pairing (`pairing.pair_home()`).
  - **Settings (`设置`)**:
    - Added `codex_enabled` alongside `antigravity_enabled` under the new `Monitored agents` (`group.agents`) card in `Settings > Automatic recovery` (`settings.py`, `settings_schema.py`, `gui/SettingsPage.cs`, `runtime/{app,homes,loop}.py`), excluded from MCP edits.
    - Added `antigravity_homes` (up to 3 custom paths), `antigravity_auto_discover` toggle, and `codex_exe` / `agy_exe` Browse / Auto-detect controls in `Settings > Advanced` (`src/codex_auto_resume/antigravity_homes.py`, `gui/SettingsAntigravity.cs`), with duplicate/overlap validation, `restore_defaults()` preservation, and diagnostics path masking in `diagnostics.py`.
    - Split protobuf trajectory decoding into `src/codex_auto_resume/antigravity/trajectory.py` to keep `antigravity/history.py` within module size budgets.
  - **Localization & Release Build**: Updated all 22 `locales/*.json` + 21 `build/l10n/*.basis.json` catalogs, updated `gui/WindowAudit.cs` (`AuditedVersions` aligned with single-package `"standard"` edition), restored `assets/make_icon.py`-encoded `assets/agent-auto-resume.ico`, added `"docs/EDITIONS.md"` to `build/make_release.py:APP_FILES` and restored required-contents validation in `.github/workflows/release.yml`, rebuilt `build/AgentAutoResumeSettings.exe` (`1,719,808 B`, sha256 `e94b8b789202060a232a2bba5b9231fb54a79cfc285da587254b6f58fa2c974d`), `build/dist/1.0.0/AgentAutoResume-v1.0.0-win-x64.zip` (`16.22 MB`, sha256 `6469a49c532570eaaa2ddbaf459e1a44d64744fc2bdef0417b75b8d3fa2ad150`), `build/dist/1.0.0/AgentAutoResume-Setup-v1.0.0.exe` (`17.00 MB`, sha256 `e347b90a3ee25fa32237b3848be669a33dca73f57610214fa22307f81e02187a`), self-contained app bundle `build/dist/AgentAutoResume/AgentAutoResumeSettings.exe` (preserving existing `config/` and `logs/`), and Start Menu / Desktop shortcut `%USERPROFILE%\Desktop\Agent Auto Resume.lnk`.
  - **GitHub Release `v1.0.0` & Live Download Verification**: Fixed `advanced/tests/test_advanced_report_document.py` (`zhangshuo-master` owner check, commit `4dcaf77a2`), updated `README.md` (`62d2418cd`) and GitHub About metadata, created GitHub Release [`v1.0.0`](https://github.com/ZhangShuo-Master/Agent-auto-resume-windows/releases/tag/v1.0.0) (`468838187`, tag `v1.0.0` @ `4dcaf77a2`) with all 4 assets (`AgentAutoResume-v1.0.0-win-x64.zip` [`6469a49c532570eaaa2ddbaf459e1a44d64744fc2bdef0417b75b8d3fa2ad150`], `AgentAutoResume-Setup-v1.0.0.exe` [`e347b90a3ee25fa32237b3848be669a33dca73f57610214fa22307f81e02187a`], and both `.sha256` sidecars), pinned `1.0.0` in `scripts/release.json`, and verified unauthenticated public HTTPS download, `bootstrap.ps1` `Get-PinnedDigest`/`Test-Archive`/`-CheckOnly`, and `smoke_archive.py` end-to-end.
  - **Visual Verification**: Captured and visually inspected screenshots (`ui_overview.png`, `ui_diagnostics.png`, `ui_diagnostics_bottom.png`, `ui_settings_recovery.png`, `ui_settings_advanced.png`, `ui_settings_advanced_bottom.png`) confirming clean `zh-CN` rendering of both engines, all 8 green `Antigravity 兼容性` badges, `受监控代理`, `Antigravity 主目录`, and `引擎可执行文件` controls.
- **Reconciliation & Full Verification Executed (2026-12-04)**:
  - Reconciled all single-package `1.0.0` test expectations (`test_layers.py` for `brand.artwork`, `test_gui_versions.py`, `test_plugin.py` `ReleaseNotesTests` & `ReleaseWorkflowTests`, `test_edition.py`, `test_privacy_claims.py` `v0.6.26`).
  - `brand.artwork.pixels(32)` verified directly against both repo source and bundled `runtime/python.exe` (`4096` RGBA bytes).
  - `make_setup.py --check --dist build/dist/1.0.0`, `edition_audit.py --dist build/dist/1.0.0`, `legacy_bootstraps.py --dist build/dist/1.0.0`, and `smoke_archive.py build/dist/1.0.0/AgentAutoResume-v1.0.0-win-x64.zip 1.0.0`: **all passed** (exit 0).
  - `tests.test_layers`, `test_gui_versions`, `test_plugin`, `test_edition`, `test_privacy_claims`, `test_structural_invariants`, `test_release_unread_modules`, `test_setup`, `test_release_kinds`, `test_release_titles`, `test_update_check`, `test_convergence.BootstrapTests.test_required_contents_match_the_release_workflow`: **321 tests in 74.183s OK (skipped=4)**
  - `tests.test_antigravity_{runtime,engine_e2e,pairing,source,usage}`, `test_wire_types`, `test_wire_goldens`, `test_consumer_fields`, `test_defaults_golden`, `test_domain_vectors`, `test_sizes`, `test_l10n`, `test_panel_fallbacks`: **145 tests in 94.831s OK**
  - `tests.test_guiscan`, `test_gui_one_line`, `test_gui_editors_in_steps`, `test_gui_compat`, `test_gui_cleared_disposed`, `test_gui_pages_ready_ahead`, `test_gui_v0617_diagnostics`, `test_gui_power_action`: **130 tests in 107.458s OK**
  - `tests.test_control`, `test_cli`, `test_diagnostics`, `test_checkup`, `test_rescan`, `test_settings_homes` (`AGENT_AUTO_RESUME_LANG=en`): **239 tests in 36.078s OK**
  - `python -X utf8 build/l10n.py check` (`every catalog is complete and current`), `python -X utf8 scripts/test_parts.py --check` (`ok: true`, 8,754 + 3,456 tests), `git diff --check` (exit 0).
  - Earlier layout check: `tests.test_gui_layout` (65/71) and `tests.test_gui_layout_audit_4` (`zh-CN`, `tr`, `id` passed across all 5 DPI scalings; `versions`, `statesCanary`, `statesLineCanary`, `en`, `zh-TW`, `ar`, `shortest <= SHORTEST_AT_150`, `AuditNames` all passed; remaining subtests in `hu`/`ru`/`pl`/`pt-BR`/`cs`/`fr` stem from wider Chinese-Windows `Microsoft YaHei UI 9pt` host font metrics on untouched upstream translations).

---

## Active Risks, Constraints & Collaboration Checkpoints

- **Non-disruptive UX constraint**: Existing Codex workflows, Tray icon/Popup/Notification card UX, WinForms Dashboard (`AgentAutoResumeSettings.exe`), `controlcli` wire formats, MCP tool surface, and `settings` defaults remain intact.
- **Upstream structural invariants**:
  - `tests/srcscan.py`: All new Python modules under `src/` must be tracked in Git (`git add`) before structural scans run.
  - `tests/test_structural_invariants.py` (`OneSenderTests`): Only `engine/dispatch.py` (`DispatchMixin.dispatch`) may invoke `.send(...)` across `src/`.
  - `tests/test_codex_schema.py` (`OneHomeForTheSqlTests`): Non-store SQLite reads outside `codex/history.py`, `compat/probes.py`, `ownreport/reading.py` require explicit allowlisting.
  - `tests/test_privacy_claims.py`: Loopback-only HTTP IPC in `antigravity/loopback.py` must strictly connect to `127.0.0.1` and satisfy AST/networking privacy audits.
  - `tests/test_l10n.py` + `build/l10n.py check`: Any new UI/setting keys require updates across all 22 `locales/*.json` files and 21 `build/l10n/*.basis.json` digest files.
  - `tests/test_defaults_golden.py`, `tests/test_wire_goldens.py`, `tests/test_guiscan.py`: Track settings additions, wire snapshots, and C# type/partial counts deliberately.
- **Codex Collaboration Dispatches**:
  - **Round 1 (Design Review)**: **Completed (`succeeded`)** — `task_id`: `task_22a66064aa13`, `dispatch_id`: `ctx_679fcb8f50a7`, `run_id`: `run_460de1f6f366`. Key P0/P1/P2 findings folded: corrected `Backend.loaded()` / `app_identity()` contract (`"loaded"` + live server for dispatch; no fake app for offline), immediate `SendUserCascadeMessage` + `DeleteQueuedUserInputStep` cancellation, Win32 TCP listener ownership binding, protobuf turn grouping via `execution_id`, 25-method `LocalSource` matrix, and Hermes/MAX_HOMES=4 isolation.
  - **Round 2 (Implementation & Verification Review)**: **Completed (`succeeded`)** — `task_id`: `task_29b33f52cb08`, `dispatch_id`: `ctx_f3ab393e76d0`, `run_id`: `run_460de1f6f366`. Audited changes against `b919fb759`: 0 P0, 5 P1, 5 P2 reported; all 5 P1 + 5 P2 resolved with regression tests and 807 post-edit tests passing.
  - **Codex Quota-Exhaustion Rule**: If any Codex worker hits session/weekly usage limits before calling `worker_done`, stop the worker (`orca orchestration worker-stop --dispatch <dispatch_id>`), record `task_id`, `dispatch_id`, completed progress, and reset time here, and pause waiting for quota refresh + `--retry-of <dispatch_id>`.
