# Agent-auto-resume-windows 项目协作与发布强制规则

本仓库（`https://github.com/ZhangShuo-Master/Agent-auto-resume-windows`）每次完成更新时，必须严格遵守以下两项规则：

## 1. 同步更新 GitHub 链接与项目介绍
- 每次功能开发、修复或发行变更完成后，检查并同步更新 `README.md`、相关文档，以及 GitHub 仓库的 **About**（Description 与 Topics）。
- 确保所有仓库地址、文档地址、插件清单及下载链接均指向 `https://github.com/ZhangShuo-Master/Agent-auto-resume-windows`，无失效分支/死链或旧上游下载链接残留。
- 将最新变更提交并推送到 `origin/main`。

## 2. 严格递增版本号并发布新的 GitHub Release
凡涉及应用代码、GUI、脚本、安装器或发行包内容的更新（仅修改本规则文件或纯维护笔记且不改变已发布安装包行为时除外），必须按顺序完成以下发布闭环，确保用户端的“检查更新 / 每周更新提示”和 Codex 插件安装链路均可正常发现并校验新版本：

1. **严格递增版本号并记录变更日志**：
   - 在 `.codex-plugin/plugin.json` 中严格递增 `"version"`（例如 `1.0.0` -> `1.0.1` 或 `1.1.0`；绝不复用或覆盖已发布旧版本的不可变 GitHub Release 资产）。
   - 在 `docs/CHANGELOG.md` 顶部补充对应 `## vX.Y.Z — ...` 更新条目（应用内升级弹窗与 Release 说明均依赖该条目）。

2. **重新编译、打包并通过 4 项发布门禁**：
   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File .\build\make_gui.ps1
   python -X utf8 build/make_release.py --output build/dist/X.Y.Z
   python -X utf8 build/release_notes.py X.Y.Z --title --output build/dist/X.Y.Z/release-title.txt
   python -X utf8 build/release_notes.py X.Y.Z --output build/dist/X.Y.Z/release-notes.md
   python -X utf8 build/make_setup.py --check --dist build/dist/X.Y.Z
   python -X utf8 build/edition_audit.py --dist build/dist/X.Y.Z
   python -X utf8 build/legacy_bootstraps.py --dist build/dist/X.Y.Z
   python -X utf8 build/smoke_archive.py build/dist/X.Y.Z/AgentAutoResume-vX.Y.Z-win-x64.zip X.Y.Z
   ```

3. **推送 `main` 并发布新的 GitHub Release `vX.Y.Z`**：
   - 提交版本变更并推送到 `origin/main`。
   - 基于该提交创建 Tag `vX.Y.Z` 并创建新的 GitHub Release（正式版设为 `latest`；预发布版如 `vX.Y.Z-beta` 标记为 `prerelease` 且不设为 `latest`）。
   - 完整上传全部 4 个标准产物：
     - `AgentAutoResume-vX.Y.Z-win-x64.zip`
     - `AgentAutoResume-vX.Y.Z-win-x64.zip.sha256`
     - `AgentAutoResume-Setup-vX.Y.Z.exe`
     - `AgentAutoResume-Setup-vX.Y.Z.exe.sha256`

4. **回填 SHA-256 校验值并实测公网下载链路**：
   - 通过未认证公网 HTTPS 下载新发布的 4 个产物并核对实际 SHA-256 与 `.sha256` 伴随文件完全一致。
   - 将新发布 `AgentAutoResume-vX.Y.Z-win-x64.zip` 的 64 位小写 SHA-256 写入 `scripts/release.json` 的 `sha256["X.Y.Z"]`（预发布版按规范不写死哈希），同步记录到 `PROJECT_STATUS.md` 并推送至 `origin/main`。
   - 验证 `https://github.com/ZhangShuo-Master/Agent-auto-resume-windows/releases/latest` 跳转（正式版）、`raw.githubusercontent.com/.../main/scripts/release.json` 与 `scripts/bootstrap.ps1 -CheckOnly` 链路正常。
