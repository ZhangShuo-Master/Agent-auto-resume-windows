// Agent Auto Resume - Antigravity homes and engine executables in Settings > Advanced.

using System;
using System.Collections.Generic;
using System.IO;
using System.Windows.Forms;

namespace AgentAutoResume
{
    internal sealed partial class SettingsForm
    {
        private TableLayoutPanel agHomesCard, agHomesRows;
        private Label agHomesEmpty, agHomesRefusal;
        private Button agHomesAdd;
        private CheckBox agAutoDiscoverSwitch;
        private bool agAutoDiscoverSetting;
        private List<Dictionary<string, object>> agHomesShown = new List<Dictionary<string, object>>();
        private string agHomesSignature;

        private Label codexExeLabel, agyExeLabel, enginePathsRefusal;
        private Button codexExeBrowse, codexExeReset, agyExeBrowse, agyExeReset;

        // ------------------------------------------------------------------ Antigravity homes
        private void BuildAntigravityHomes(TableLayoutPanel stack)
        {
            agHomesCard = NewGroup(S("ag_homes.title", "Antigravity homes"), stack);
            agHomesCard.Controls[0].Anchor = AnchorStyles.Left | AnchorStyles.Right | AnchorStyles.Top;
            agHomesCard.Controls.Add(HelpText(S("ag_homes.help",
                "Standard Antigravity Desktop and CLI homes under your user profile are discovered automatically when enabled below. Add up to three additional Antigravity home folders. Changes apply at once; Save does not change them.")));
            agHomesRows = new TableLayoutPanel();
            agHomesRows.AutoSize = true;
            agHomesRows.AutoSizeMode = AutoSizeMode.GrowAndShrink;
            agHomesRows.ColumnCount = 1;
            agHomesRows.Dock = DockStyle.Top;
            agHomesRows.Margin = Pad(0, 2, 0, 2);
            agHomesRows.BackColor = Palette.Card;
            agHomesCard.Controls.Add(agHomesRows);

            agHomesEmpty = HelpText("");
            agHomesCard.Controls.Add(agHomesEmpty);
            agHomesRefusal = HelpText("");
            agHomesRefusal.ForeColor = Palette.Danger;
            agHomesCard.Controls.Add(agHomesRefusal);
            ShowLine(agHomesEmpty, "");
            ShowLine(agHomesRefusal, "");

            agHomesAdd = MakeButton(S("ag_homes.add", "Add an Antigravity home..."), false, delegate { AddAntigravityHome(); });
            agHomesAdd.Anchor = AnchorStyles.Left | AnchorStyles.Top;
            agHomesAdd.Margin = Pad(0, 6, 0, 0);
            agHomesCard.Controls.Add(agHomesAdd);

            agAutoDiscoverSwitch = NewCheck(S("ag_homes.auto_discover",
                "Automatically discover default Antigravity homes on this PC"), true, false);
            agAutoDiscoverSwitch.Margin = Pad(0, 10, 0, 2);
            agAutoDiscoverSwitch.CheckedChanged += delegate
            {
                if (!agAutoDiscoverSetting) WriteAgAutoDiscover(agAutoDiscoverSwitch.Checked);
            };
            agHomesCard.Controls.Add(agAutoDiscoverSwitch);
            agHomesCard.Controls.Add(HelpText(S("ag_homes.auto_discover_help",
                "Watches %USERPROFILE%\\.gemini\\antigravity and %USERPROFILE%\\.gemini\\antigravity-cli when present.")));
            ShowAntigravityHomes();
        }

        private void LoadAntigravityHomesWhereShown()
        {
            if (currentPage != "settings" || currentSection != "advanced") return;
            LoadAntigravityStatus(false);
        }

        private void ApplyAntigravityHomesView(Dictionary<string, object> agStatus)
        {
            if (agHomesCard == null || agStatus == null) return;
            var shown = new List<Dictionary<string, object>>();
            foreach (object item in Items(agStatus, "homes") ?? new List<object>())
            {
                var agHomeItem = item as Dictionary<string, object>;
                if (agHomeItem != null) shown.Add(agHomeItem);
            }
            agHomesShown = shown;
            bool autoDiscover = !Equals(Get(agStatus, "auto_discover"), false);
            if (agAutoDiscoverSwitch != null && agAutoDiscoverSwitch.Checked != autoDiscover)
            {
                agAutoDiscoverSetting = true;
                agAutoDiscoverSwitch.Checked = autoDiscover;
                agAutoDiscoverSetting = false;
            }
            ShowAntigravityHomes();
        }

        private void ShowAntigravityHomes()
        {
            if (agHomesRows == null) return;
            var signature = new System.Text.StringBuilder();
            foreach (var agHomeItem in agHomesShown)
                signature.Append(Str(agHomeItem, "key")).Append('|')
                         .Append(Str(agHomeItem, "alias")).Append('|')
                         .Append(Str(agHomeItem, "path")).Append('|')
                         .Append(Str(agHomeItem, "state")).Append('\n');
            string sig = signature.ToString();
            agHomesAdd.Enabled = AgExtras().Count < HomesMax;
            ShowLine(agHomesEmpty, agHomesShown.Count == 0
                ? S("ag_homes.empty", "No Antigravity homes configured or found yet.") : "");
            if (sig == agHomesSignature) return;
            agHomesSignature = sig;
            agHomesRows.SuspendLayout();
            ClearDisposing(agHomesRows);
            foreach (var agHomeItem in agHomesShown)
            {
                bool extra = !string.IsNullOrEmpty(Str(agHomeItem, "key"));
                var line = HelpText(HomeLine(Str(agHomeItem, "alias"), Str(agHomeItem, "path"),
                                             HomeStateName(Str(agHomeItem, "state"))));
                line.ForeColor = Ink;
                agHomesRows.Controls.Add(line);
                if (!extra) continue;
                FlowLayoutPanel actions = ButtonRow();
                actions.BackColor = Palette.Card;
                actions.Dock = DockStyle.None;
                actions.Padding = Pad(0, 2, 0, 6);
                string path = Str(agHomeItem, "path");
                actions.Controls.Add(MakeButton(S("homes.rename", "Rename..."), false, delegate { RenameAntigravityHome(path); }));
                actions.Controls.Add(MakeButton(S("homes.remove", "Remove"), false, delegate { RemoveAntigravityHome(path); }));
                agHomesRows.Controls.Add(actions);
            }
            agHomesRows.ResumeLayout();
        }

        private List<Dictionary<string, object>> AgExtras()
        {
            var found = new List<Dictionary<string, object>>();
            foreach (var agHomeItem in agHomesShown)
            {
                if (string.IsNullOrEmpty(Str(agHomeItem, "key")) || Str(agHomeItem, "path") == null) continue;
                var agEntry = new Dictionary<string, object>();
                agEntry["path"] = Str(agHomeItem, "path");
                agEntry["alias"] = Str(agHomeItem, "alias") ?? "";
                found.Add(agEntry);
            }
            return found;
        }

        private void AddAntigravityHome()
        {
            if (AgExtras().Count >= HomesMax) return;
            string path;
            using (var picker = new FolderBrowserDialog())
            {
                picker.Description = S("ag_homes.pick", "Choose an Antigravity home: a folder with Antigravity's state in it");
                picker.ShowNewFolderButton = false;
                if (picker.ShowDialog(this) != DialogResult.OK || string.IsNullOrEmpty(picker.SelectedPath)) return;
                path = picker.SelectedPath;
            }
            string name = Path.GetFileName(path.TrimEnd('\\', '/'));
            string alias = AskAlias(string.IsNullOrEmpty(name) ? path : name,
                                    S("ag_homes.alias", "Name for this Antigravity home"));
            if (alias == null) return;
            var homes = AgExtras();
            var agEntry = new Dictionary<string, object>();
            agEntry["path"] = path;
            agEntry["alias"] = alias;
            homes.Add(agEntry);
            WriteAntigravityHomes(homes);
        }

        private void RenameAntigravityHome(string path)
        {
            var homes = AgExtras();
            foreach (var agEntry in homes)
            {
                if (Str(agEntry, "path") != path) continue;
                string alias = AskAlias(Str(agEntry, "alias"),
                                        S("ag_homes.alias", "Name for this Antigravity home"));
                if (alias == null) return;
                agEntry["alias"] = alias;
                WriteAntigravityHomes(homes);
                return;
            }
        }

        private void RemoveAntigravityHome(string path)
        {
            var homes = AgExtras();
            homes.RemoveAll(delegate(Dictionary<string, object> agEntry) { return Str(agEntry, "path") == path; });
            WriteAntigravityHomes(homes);
        }

        private void WriteAntigravityHomes(List<Dictionary<string, object>> homes)
        {
            var list = new List<object>();
            foreach (var agEntry in homes) list.Add(agEntry);
            var agChanges = new Dictionary<string, object>();
            agChanges["antigravity_homes"] = list;
            ShowLine(agHomesRefusal, "");
            CallAsync("update", Json.Write(agChanges), delegate(Dictionary<string, object> reply)
            {
                if (!Ok(reply))
                {
                    ShowLine(agHomesRefusal, S("homes.refused", "Not saved: {reason}", "reason", Str(reply, "error") ?? ""));
                    return;
                }
                agHomesSignature = null;
                LoadAntigravityStatus(false);
                RefreshNow();
            });
        }

        private void WriteAgAutoDiscover(bool on)
        {
            var agChanges = new Dictionary<string, object>();
            agChanges["antigravity_auto_discover"] = on;
            ShowLine(agHomesRefusal, "");
            CallAsync("update", Json.Write(agChanges), delegate(Dictionary<string, object> reply)
            {
                if (!Ok(reply))
                {
                    ShowLine(agHomesRefusal, S("homes.refused", "Not saved: {reason}", "reason", Str(reply, "error") ?? ""));
                    return;
                }
                LoadAntigravityStatus(false);
                RefreshNow();
            });
        }

        // ------------------------------------------------------------------ Engine executables
        private void BuildEnginePaths(TableLayoutPanel stack)
        {
            TableLayoutPanel card = NewGroup(S("engines.paths.title", "Engine executables"), stack);
            card.Controls[0].Anchor = AnchorStyles.Left | AnchorStyles.Right | AnchorStyles.Top;
            card.Controls.Add(HelpText(S("engines.paths.help",
                "Leave on Auto-detect unless an engine binary is installed in a custom location. Changes apply at once; Save does not change them.")));

            codexExeLabel = HelpText(EnginePathText("engines.paths.codex", "Codex CLI (codex.exe)", null));
            codexExeLabel.ForeColor = Ink;
            codexExeLabel.Margin = Pad(0, 6, 0, 2);
            card.Controls.Add(codexExeLabel);
            FlowLayoutPanel codexActions = ButtonRow();
            codexActions.BackColor = Palette.Card;
            codexActions.Dock = DockStyle.None;
            codexActions.Padding = Pad(0, 2, 0, 8);
            codexExeBrowse = MakeButton(S("engines.paths.browse", "Browse..."), false,
                delegate { PickEnginePath("codex_exe", "codex.exe", S("engines.paths.pick_codex", "Select codex.exe")); });
            codexExeReset = MakeButton(S("engines.paths.auto", "Auto-detect"), false,
                delegate { WriteEnginePath("codex_exe", null); });
            codexExeReset.Enabled = false;
            codexActions.Controls.Add(codexExeBrowse);
            codexActions.Controls.Add(codexExeReset);
            card.Controls.Add(codexActions);

            agyExeLabel = HelpText(EnginePathText("engines.paths.agy", "Antigravity CLI (agy.exe)", null));
            agyExeLabel.ForeColor = Ink;
            agyExeLabel.Margin = Pad(0, 6, 0, 2);
            card.Controls.Add(agyExeLabel);
            FlowLayoutPanel agyActions = ButtonRow();
            agyActions.BackColor = Palette.Card;
            agyActions.Dock = DockStyle.None;
            agyActions.Padding = Pad(0, 2, 0, 4);
            agyExeBrowse = MakeButton(S("engines.paths.browse", "Browse..."), false,
                delegate { PickEnginePath("agy_exe", "agy.exe", S("engines.paths.pick_agy", "Select agy.exe")); });
            agyExeReset = MakeButton(S("engines.paths.auto", "Auto-detect"), false,
                delegate { WriteEnginePath("agy_exe", null); });
            agyExeReset.Enabled = false;
            agyActions.Controls.Add(agyExeBrowse);
            agyActions.Controls.Add(agyExeReset);
            card.Controls.Add(agyActions);

            enginePathsRefusal = HelpText("");
            enginePathsRefusal.ForeColor = Palette.Danger;
            card.Controls.Add(enginePathsRefusal);
            ShowLine(enginePathsRefusal, "");
        }

        private string EnginePathText(string key, string fallback, string path)
        {
            string shown = string.IsNullOrEmpty(path) ? S("engines.paths.auto", "Auto-detect") : path;
            return HomeLine(S(key, fallback), shown);
        }

        private void ApplyEnginePathsStatus(Dictionary<string, object> status)
        {
            if (codexExeLabel == null || status == null) return;
            var agHomeSettings = Map(status, "settings");
            string codexExe = Str(agHomeSettings, "codex_exe");
            string agyExe = Str(agHomeSettings, "agy_exe");
            codexExeLabel.Text = EnginePathText("engines.paths.codex", "Codex CLI (codex.exe)", codexExe);
            agyExeLabel.Text = EnginePathText("engines.paths.agy", "Antigravity CLI (agy.exe)", agyExe);
            if (codexExeReset != null) codexExeReset.Enabled = !string.IsNullOrEmpty(codexExe);
            if (agyExeReset != null) agyExeReset.Enabled = !string.IsNullOrEmpty(agyExe);
        }

        private void PickEnginePath(string settingName, string fileName, string title)
        {
            using (var dialog = new OpenFileDialog())
            {
                dialog.Title = title;
                dialog.Filter = fileName + "|" + fileName + "|All files (*.*)|*.*";
                dialog.CheckFileExists = true;
                dialog.Multiselect = false;
                if (dialog.ShowDialog(this) != DialogResult.OK || string.IsNullOrEmpty(dialog.FileName)) return;
                WriteEnginePath(settingName, dialog.FileName);
            }
        }

        private void WriteEnginePath(string settingName, string path)
        {
            var agChanges = new Dictionary<string, object>();
            agChanges[settingName] = path;
            ShowLine(enginePathsRefusal, "");
            CallAsync("update", Json.Write(agChanges), delegate(Dictionary<string, object> reply)
            {
                if (!Ok(reply))
                {
                    ShowLine(enginePathsRefusal, S("homes.refused", "Not saved: {reason}", "reason", Str(reply, "error") ?? ""));
                    return;
                }
                LoadAntigravityStatus(false);
                RefreshNow();
            });
        }
    }
}
