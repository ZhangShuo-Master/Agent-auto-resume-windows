r"""Diagnostics' watcher button follows the watcher's state, both ways (v0.6.20 final, the live re-check's finding 4).

With the watcher stopped, Diagnostics still offered "Stop watcher" while the header offered "Start watcher" (and that one
worked). The one button there is the header's twin now: from the status the header's Start reads (ApplyStatus), it says
Stop watcher while the watcher runs - or is not known to - and Start watcher while it is stopped, and it is greyed while an
action or the start is in flight, as the header's is, with the header's light the working one for whatever is in flight
(the owner's rule of v0.6.20: every in-progress state shows as in progress; BusyLight, StartWatcher).

The real compiled window is built in the probe's own process as test_gui_v065_rows builds it - a bridge rooted where nothing
is, a window far off the screen that is never shown on anyone's desktop. Nothing here presses the button: Start watcher
would ask the bridge to start a watcher.

    python -m unittest tests.test_gui_diagnostics_watcher_button       (a GUI module: gui_lock.sh)
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
import unittest

import guiscan

from codex_auto_resume import l10n, settings

from test_gui_layout import fullest_snapshot
from test_gui_v0611_access import NO_WINDOW, compile_window, reply, run_probe

ROOT = Path(__file__).resolve().parents[1]
CSC = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Microsoft.NET" / "Framework64" / "v4.0.30319" / "csc.exe"
POWERSHELL = (Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32"
              / "WindowsPowerShell" / "v1.0" / "powershell.exe")
LOCALES = ("en", "ko", "ar", "he")

PROBE = r"""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing
Add-Type -AssemblyName System.Windows.Forms
[Windows.Forms.Application]::EnableVisualStyles()
[Windows.Forms.Application]::SetCompatibleTextRenderingDefault($false)
[Windows.Forms.Application]::SetUnhandledExceptionMode('ThrowException')
Add-Type -ReferencedAssemblies System.Windows.Forms, System.Drawing -TypeDefinition @'
using System;
using System.Drawing;
using System.Runtime.InteropServices;
using System.Windows.Forms;
public class QuietForm : Form {
    protected override bool ShowWithoutActivation { get { return true; } }
    protected override CreateParams CreateParams { get { CreateParams cp = base.CreateParams; cp.ExStyle |= 0x08000000 | 0x80; return cp; } }
}
public static class Placer {
    [DllImport("user32.dll")] static extern bool SetWindowPos(IntPtr hWnd, IntPtr after, int x, int y, int cx, int cy, uint flags);
    public static void Size(Control child, int width, int height) { SetWindowPos(child.Handle, IntPtr.Zero, 0, 0, width, height, 0x0002 | 0x0004 | 0x0010); }
}
'@
$assembly = [Reflection.Assembly]::LoadFile($env:CAR_EXE)
$static = [Reflection.BindingFlags]'Static,NonPublic,Public'
$instance = [Reflection.BindingFlags]'Instance,NonPublic,Public'
$form = $assembly.GetType('AgentAutoResume.SettingsForm', $true)
$palette = $assembly.GetType('AgentAutoResume.Palette', $true)
$soft = $assembly.GetType('AgentAutoResume.Soft', $true)
$parse = $assembly.GetType('AgentAutoResume.Json', $true).GetMethod('Parse', $static)
$work = [string]$env:CAR_WORK
$utf8 = New-Object Text.UTF8Encoding $false
function Read-Json([string]$name) { return $parse.Invoke($null, [object[]]@([IO.File]::ReadAllText((Join-Path $work $name), $utf8))) }
function Get-Field($target, [string]$name) { return $form.GetField($name, $instance).GetValue($target) }
function Invoke-Window($target, [string]$name, [object[]]$arguments) {
    $method = @($form.GetMethods($instance) | Where-Object { $_.Name -eq $name -and $_.GetParameters().Count -eq $arguments.Count })[0]
    return $method.Invoke($target, $arguments)
}
function Pump([int]$ms) { $sw = [Diagnostics.Stopwatch]::StartNew(); do { [Windows.Forms.Application]::DoEvents(); Start-Sleep -Milliseconds 2 } while ($sw.ElapsedMilliseconds -lt $ms) }
$soft.GetField('ReduceMotionSetting', $static).SetValue($null, $true)
$null = $palette.GetMethod('Adopt', $static).Invoke($null, [object[]]@('light'))
$systemScale = [double]$form.GetField('SystemScale', $static).GetValue($null)
$form.GetField('dpiScale', $static).SetValue($null, [double]1.0)
$factor = [single](1.0 / $systemScale)
$box = [Drawing.SystemFonts]::MessageBoxFont
[Drawing.Font]$font = New-Object Drawing.Font $box.FontFamily, ($box.SizeInPoints * $factor), $box.Style, ([Drawing.GraphicsUnit]::Point)
$nowhere = [string](Join-Path $work 'nowhere')
$bridgeType = $assembly.GetType('AgentAutoResume.Bridge', $true)
$persistentType = $assembly.GetType('AgentAutoResume.PersistentBridge', $true)
$three = @($form.GetConstructors($instance) | Where-Object { $_.GetParameters().Count -eq 3 })[0]
$out = @{}
foreach ($locale in (ConvertFrom-Json $env:CAR_LOCALES)) {
    $frame = New-Object QuietForm
    $frame.FormBorderStyle = 'None'; $frame.ShowInTaskbar = $false; $frame.StartPosition = 'Manual'
    $frame.Location = New-Object Drawing.Point -30000, -30000
    $opening = New-Object Drawing.Size ([int]$form.GetField('OpeningWidth', $static).GetValue($null)), ([int]$form.GetField('OpeningHeight', $static).GetValue($null))
    $frame.ClientSize = $opening
    $once = $bridgeType.GetConstructors($instance)[0].Invoke([object[]]@($nowhere))
    $bridge = $persistentType.GetConstructors($instance)[0].Invoke([object[]]@($nowhere, $once))
    $window = $three.Invoke([object[]]@($bridge, (Read-Json ('strings-' + $locale + '.json')), $font.PSObject.BaseObject))
    $form.GetField('auditing', $instance).SetValue($window, $true)
    $window.TopLevel = $false
    $window.FormBorderStyle = 'None'
    $window.MinimumSize = [Drawing.Size]::Empty
    $window.Location = [Drawing.Point]::Empty
    $window.ClientSize = $opening
    $frame.Controls.Add($window)
    [Placer]::Size($window, $opening.Width, $opening.Height)
    $startButton = Get-Field $window 'startButton'
    $dot = Get-Field $window 'stateDot'
    $state = $dot.GetType().GetProperty('State', $instance)
    # The Diagnostics page is built when it is first shown: the button is read after that.
    function Look([string]$name) {
        Pump 40
        $stopButton = Get-Field $window 'stopButton'
        return @{ name = $name; text = [string]$stopButton.Text; enabled = [bool]$stopButton.Enabled
                  start = [bool]$startButton.Visible; startEnabled = [bool]$startButton.Enabled
                  light = [string]$state.GetValue($dot, $null) }
    }
    $steps = @()
    Invoke-Window $window 'ApplySnapshot' @((Read-Json 'running.json'))
    $null = Invoke-Window $window 'ShowPage' @('diagnostics')
    $window.Visible = $true
    $frame.Show()
    Pump 100
    $steps += ,(Look 'running')
    Invoke-Window $window 'ApplySnapshot' @((Read-Json 'stopped.json'))
    $steps += ,(Look 'stopped')
    # An action in flight while it is stopped: both buttons wait.
    $null = Invoke-Window $window 'SetBusy' @($true)
    $steps += ,(Look 'stopped, busy')
    $null = Invoke-Window $window 'SetBusy' @($false)
    $steps += ,(Look 'stopped, idle again')
    # The start in flight (StartWatcher sets it; nothing here starts one).
    $form.GetField('starting', $instance).SetValue($window, $true)
    $null = Invoke-Window $window 'UpdateWatcherButton' @()
    $steps += ,(Look 'stopped, starting')
    $form.GetField('starting', $instance).SetValue($window, $false)
    $null = Invoke-Window $window 'UpdateWatcherButton' @()
    Invoke-Window $window 'ApplySnapshot' @((Read-Json 'running.json'))
    $steps += ,(Look 'running again')
    # An action in flight while it runs: the button waits, and the header's light is the working one.
    $null = Invoke-Window $window 'SetBusy' @($true)
    $steps += ,(Look 'running, busy')
    $null = Invoke-Window $window 'SetBusy' @($false)
    $steps += ,(Look 'running, idle again')
    # Overview's Stop watcher button: built when Overview is shown, tracks watcher state and busy/starting.
    $null = Invoke-Window $window 'ShowPage' @('overview')
    Pump 40
    $overviewStop = Get-Field $window 'overviewStopButton'
    $toggleBtn = Get-Field $window 'toggleButton'
    Invoke-Window $window 'ApplySnapshot' @((Read-Json 'running.json'))
    Pump 40
    $window.PerformLayout()
    Pump 20
    $ovRun = @{ visible = [bool]$overviewStop.Visible; enabled = [bool]$overviewStop.Enabled
                mirrored = ($window.RightToLeft -eq 'Yes')
                tL = [int]$toggleBtn.Left; tR = [int]$toggleBtn.Right; tB = [int]$toggleBtn.Bottom
                sL = [int]$overviewStop.Left; sR = [int]$overviewStop.Right; sB = [int]$overviewStop.Bottom }
    $null = Invoke-Window $window 'SetBusy' @($true)
    $ovBusy = @{ visible = [bool]$overviewStop.Visible; enabled = [bool]$overviewStop.Enabled }
    $null = Invoke-Window $window 'SetBusy' @($false)
    $ovIdle = @{ visible = [bool]$overviewStop.Visible; enabled = [bool]$overviewStop.Enabled }
    Invoke-Window $window 'ApplySnapshot' @((Read-Json 'stopped.json'))
    Pump 40
    $ovStop = @{ visible = [bool]$overviewStop.Visible; enabled = [bool]$overviewStop.Enabled }
    # Watcher master switch in Settings disables Codex and Antigravity and drives Dirty().
    Invoke-Window $window 'ApplySnapshot' @((Read-Json 'running.json'))
    $schema = $parse.Invoke($null, [object[]]@([IO.File]::ReadAllText((Join-Path $work 'schema.json'), $utf8)))
    $settingsObj = Read-Json 'settings.json'
    $null = Invoke-Window $window 'BuildEditors' @($schema, $settingsObj)
    $editors = Get-Field $window 'editors'
    $watcherSwitch = $editors['__watcher']
    $codexSwitch = $editors['codex_enabled']
    $agSwitch = $editors['antigravity_enabled']
    Pump 20
    $wOn = @{ checked = [bool]$watcherSwitch.Checked; codex = [bool]$codexSwitch.Enabled; ag = [bool]$agSwitch.Enabled; dirty = [bool](Invoke-Window $window 'Dirty' @()) }
    $watcherSwitch.Checked = $false
    Pump 20
    $wOff = @{ checked = [bool]$watcherSwitch.Checked; codex = [bool]$codexSwitch.Enabled; ag = [bool]$agSwitch.Enabled; dirty = [bool](Invoke-Window $window 'Dirty' @()) }
    $watcherSwitch.Checked = $true
    Pump 20
    $wBack = @{ checked = [bool]$watcherSwitch.Checked; codex = [bool]$codexSwitch.Enabled; ag = [bool]$agSwitch.Enabled; dirty = [bool](Invoke-Window $window 'Dirty' @()) }
    $out[$locale] = @{ steps = $steps; overview = @{ run = $ovRun; busy = $ovBusy; idle = $ovIdle; stopped = $ovStop }; master = @{ on = $wOn; off = $wOff; back = $wBack } }
    $assembly.GetType('AgentAutoResume.Mirror', $true).GetField('Window', $static).SetValue($null, $false)
    $frame.Close()
    $frame.Dispose()
}
[IO.File]::WriteAllText((Join-Path $work 'result.json'), ($out | ConvertTo-Json -Depth 6 -Compress), $utf8)
[GC]::Collect()
[GC]::WaitForPendingFinalizers()
[Environment]::Exit(0)
"""


@unittest.skipUnless(CSC.is_file() and POWERSHELL.is_file(), "needs the in-box compiler and PowerShell")
class WatcherButtonTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        work = Path(cls.folder.name)
        exe = work / "AgentAutoResumeSettings.exe"
        subprocess.run([str(CSC), "/nologo", "/target:winexe", "/platform:x64", "/out:" + str(exe),
                        "/reference:System.dll", "/reference:System.Drawing.dll", "/reference:System.Windows.Forms.dll",
                        *[str(path) for path in guiscan.sources()]],
                       check=True, capture_output=True, timeout=300)
        cls.catalogs = {}
        for locale in LOCALES:
            cls.catalogs[locale] = l10n.catalog(locale)
            reply = {"ok": True, "language": locale, "strings": cls.catalogs[locale], "endonyms": dict(l10n.ENDONYMS),
                     "preference": locale, "system_language": locale}
            (work / ("strings-%s.json" % locale)).write_text(json.dumps(reply, ensure_ascii=False), encoding="utf-8")
        (work / "schema.json").write_text(json.dumps(settings.describe(), ensure_ascii=False), encoding="utf-8")
        (work / "settings.json").write_text(json.dumps(settings.defaults(), ensure_ascii=False), encoding="utf-8")
        running = fullest_snapshot(time.time())
        running["status"]["watcher_running"] = True
        stopped = json.loads(json.dumps(running))
        stopped["status"]["watcher_running"] = False
        for name, snapshot in (("running", running), ("stopped", stopped)):
            (work / (name + ".json")).write_text(json.dumps(snapshot, ensure_ascii=False), encoding="utf-8")
        probe = work / "button.ps1"
        probe.write_text(PROBE, encoding="utf-8")
        cls.result = subprocess.run(
            [str(POWERSHELL), "-STA", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", str(probe)],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600,
            env=dict(os.environ, CAR_EXE=str(exe), CAR_WORK=str(work), CAR_LOCALES=json.dumps(LOCALES)))
        answer = work / "result.json"
        cls.answer = (json.loads(answer.read_text(encoding="utf-8-sig"))
                      if cls.result.returncode == 0 and answer.is_file() else {})

    @classmethod
    def tearDownClass(cls):
        cls.folder.cleanup()

    def setUp(self):
        if not self.answer:
            self.fail("the probe did not run: " + (self.result.stderr or self.result.stdout)[-4000:])

    def look(self, locale, name):
        found = [step for step in self.answer[locale]["steps"] if step["name"] == name]
        self.assertEqual(len(found), 1, name)
        return found[0]

    def test_it_offers_stop_while_the_watcher_runs_and_start_while_it_is_stopped_both_ways(self):
        for locale in LOCALES:
            words = self.catalogs[locale]
            with self.subTest(locale=locale):
                stop, start = words["action.stop_watcher"], words["action.start"]
                self.assertNotEqual(stop, start)
                self.assertEqual(self.look(locale, "running")["text"], stop)
                self.assertEqual(self.look(locale, "stopped")["text"], start,
                                 "Diagnostics kept offering to stop a watcher that is stopped")
                self.assertEqual(self.look(locale, "running again")["text"], stop)

    def test_it_follows_the_status_the_headers_start_reads(self):
        for locale in LOCALES:
            with self.subTest(locale=locale):
                for name, stopped in (("running", False), ("stopped", True), ("running again", False)):
                    self.assertEqual(self.look(locale, name)["start"], stopped, "the header's Start watcher: " + name)

    def test_it_waits_while_an_action_or_the_start_is_in_flight_and_is_live_otherwise(self):
        for locale in LOCALES:
            with self.subTest(locale=locale):
                for name, enabled in (("running", True), ("stopped", True), ("stopped, busy", False),
                                      ("stopped, idle again", True), ("stopped, starting", False),
                                      ("running again", True), ("running, busy", False), ("running, idle again", True)):
                    self.assertEqual(self.look(locale, name)["enabled"], enabled, name)

    def test_the_header_s_light_is_the_working_one_while_a_running_watcher_is_busy(self):
        for locale in LOCALES:
            with self.subTest(locale=locale):
                busy, idle = self.look(locale, "running, busy"), self.look(locale, "running, idle again")
                self.assertEqual(busy["light"], "checking")
                self.assertNotEqual(idle["light"], "checking")

    def test_a_stopped_watcher_keeps_its_own_light_while_busy(self):
        for locale in LOCALES:
            with self.subTest(locale=locale):
                self.assertEqual(self.look(locale, "stopped, busy")["light"], self.look(locale, "stopped")["light"])

    def test_overview_stop_button_follows_watcher_and_busy(self):
        for locale in LOCALES:
            ov = self.answer[locale]["overview"]
            with self.subTest(locale=locale):
                self.assertTrue(ov["run"]["visible"])
                self.assertTrue(ov["run"]["enabled"])
                self.assertTrue(ov["busy"]["visible"])
                self.assertFalse(ov["busy"]["enabled"])
                self.assertTrue(ov["idle"]["visible"])
                self.assertTrue(ov["idle"]["enabled"])
                self.assertFalse(ov["stopped"]["visible"])

    def test_overview_stop_button_gap_and_alignment_in_ltr_and_rtl(self):
        for locale in LOCALES:
            run = self.answer[locale]["overview"]["run"]
            rtl = locale in ("ar", "he")
            with self.subTest(locale=locale):
                self.assertEqual(run["mirrored"], rtl)
                self.assertLessEqual(abs(run["sB"] - run["tB"]), 1)
                gap = (run["tL"] - run["sR"]) if rtl else (run["sL"] - run["tR"])
                self.assertGreaterEqual(gap, 11)
                self.assertEqual(gap, 12)

    def test_watcher_master_switch_gates_agent_switches_and_dirty(self):
        for locale in LOCALES:
            master = self.answer[locale]["master"]
            with self.subTest(locale=locale):
                self.assertTrue(master["on"]["checked"])
                self.assertTrue(master["on"]["codex"] and master["on"]["ag"])
                self.assertFalse(master["on"]["dirty"])
                self.assertFalse(master["off"]["checked"])
                self.assertFalse(master["off"]["codex"])
                self.assertFalse(master["off"]["ag"])
                self.assertTrue(master["off"]["dirty"])
                self.assertTrue(master["back"]["checked"])
                self.assertTrue(master["back"]["codex"] and master["back"]["ag"])
                self.assertFalse(master["back"]["dirty"])


class SourceTests(unittest.TestCase):
    def test_the_button_does_what_its_words_say(self):
        body = guiscan.member_body("SettingsForm", "WatcherButton")
        self.assertIn("if (watcherStopped) StartWatcher();", body)
        self.assertIn("else StopWatcher();", body)
        page = guiscan.member_body("SettingsForm", "DiagnosticsSteps")
        self.assertIn("delegate { WatcherButton(); }", page)
        self.assertNotIn("delegate { StopWatcher(); }", page)

    def test_it_is_set_where_the_header_s_start_is(self):
        # v0.6.24-beta.2 (the owner, 2026-11-17, row 17): Start watcher is the Right now card's, shown in Pause's place by
        # ShowWatcherAction from the state ApplyStatus reads - still before FollowWatcher.
        body = guiscan.member_body("SettingsForm", "ApplyStatus")
        self.assertLess(body.index("watcherOff = Equals(running, false);"), body.index("ShowWatcherAction();"))
        self.assertLess(body.index("ShowWatcherAction();"), body.index("FollowWatcher(running);"))
        self.assertIn("startButton.Visible = watcherOff;", guiscan.member_body("SettingsForm", "ShowWatcherAction"))

    def test_the_start_and_every_counted_action_grey_it(self):
        self.assertIn("stopButton.Enabled = busy == 0 && !starting;", guiscan.member_body("SettingsForm", "UpdateWatcherButton"))
        self.assertIn("UpdateWatcherButton();", guiscan.member_body("SettingsForm", "SetBusy"))
        self.assertIn("UpdateWatcherButton();", guiscan.member_body("SettingsForm", "StartWatcher"))
        self.assertIn("UpdateWatcherButton();", guiscan.member_body("SettingsForm", "StartWatcherFinished"))

    def test_watcher_save_race_settings_refresh_partial_feedback_and_audit(self):
        save = guiscan.member_body("SettingsForm", "Save")
        self.assertIn("bool watcherTouched = watcher != null && wantWatcher != watcherBaseline;", save)
        self.assertIn("if (!watcherTouched || watcher == null || !watcherKnown || wantWatcher == watcherBaseline)", save)
        self.assertIn('"settings.watcher_start_failed"', save)
        self.assertIn('"settings.watcher_stop_failed"', save)
        refresh = guiscan.member_body("SettingsForm", "RefreshFailure")
        self.assertIn("KnowWatcher(status, null);", refresh)
        audit = guiscan.member_body("SettingsForm", "AuditOverviewStop")
        self.assertIn("overviewStopButton", audit)
        self.assertIn("AuditOverviewStop(where, findings);", guiscan.member_body("SettingsForm", "AuditState"))
        self.assertIn("AuditOverviewStop(where, findings);", guiscan.member_body("SettingsForm", "AuditShortest"))
        self.assertIn("AuditOverviewStop(where, findings);", guiscan.member_body("SettingsForm", "AuditPins"))


SAVE_FAKE = r"""
using System;
using System.IO;
using System.Text.RegularExpressions;
using System.Threading;
static class Fake {
    static string ReadFlag(string dir, string name, string fallback) {
        string path = Path.Combine(dir, name);
        return File.Exists(path) ? File.ReadAllText(path).Trim() : fallback;
    }
    static string Answer(string command, string argument) {
        string dir = Environment.GetEnvironmentVariable("CAR_FAKE_STATE");
        string log = Path.Combine(dir, "asked.txt");
        if (command == "update") {
            File.WriteAllText(Path.Combine(dir, "update_entered.flag"), "1");
            string delay = Path.Combine(dir, "delay_update.flag");
            for (int i = 0; i < 400 && File.Exists(delay); i++) Thread.Sleep(25);
        }
        File.AppendAllText(log, command + "\n");
        if (command == "status") {
            string running = ReadFlag(dir, "running.txt", "true");
            return "{\"ok\":true,\"status\":{\"watcher_running\":" + running +
                   ",\"enabled\":true,\"startup_enabled\":false,\"agents_enabled\":true," +
                   "\"settings\":{\"codex_enabled\":true,\"antigravity_enabled\":true}}}";
        }
        if (command == "update") return "{\"ok\":true}";
        if (command == "start-watcher") {
            return ReadFlag(dir, "start_ok.txt", "true") == "true"
                ? "{\"ok\":true,\"result\":{\"state\":\"running\"}}"
                : "{\"ok\":false,\"error\":\"fake start failed\"}";
        }
        if (command == "stop-watcher") {
            return ReadFlag(dir, "stop_ok.txt", "true") == "true"
                ? "{\"ok\":true,\"result\":{\"state\":\"stopped\"}}"
                : "{\"ok\":false,\"error\":\"fake stop failed\"}";
        }
        return "{\"ok\":false,\"error\":\"unknown:" + command + "\"}";
    }
    static int Main(string[] args) {
        int options = 0;
        while (options + 1 < args.Length && args[options] == "-X") options += 2;
        if (options > 0) { var rest = new string[args.Length - options]; Array.Copy(args, options, rest, 0, rest.Length); args = rest; }
        string command = args.Length > 3 ? args[3] : "";
        if (command != "serve") {
            string argument = args.Length > 4 && args[4] == "-" ? Console.In.ReadToEnd() : "";
            Console.Out.Write(Answer(command, argument));
            return 0;
        }
        string line;
        while ((line = Console.In.ReadLine()) != null) {
            string id = Regex.Match(line, "\"id\":(\\d+)").Groups[1].Value;
            string name = Regex.Match(line, "\"command\":\"([a-z_-]+)\"").Groups[1].Value;
            Match given = Regex.Match(line, "\"argument\":(\\{[^}]*\\})");
            Console.Out.Write("{\"id\":" + id + ",\"reply\":" + Answer(name, given.Success ? given.Groups[1].Value : "") + "}\n");
            Console.Out.Flush();
        }
        return 0;
    }
}
"""

SAVE_PROBE = r"""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing
Add-Type -AssemblyName System.Windows.Forms
$assembly = [Reflection.Assembly]::LoadFile($env:CAR_EXE)
$flags = [Reflection.BindingFlags]'Instance,Static,NonPublic,Public'
$FormType = $assembly.GetType('AgentAutoResume.SettingsForm', $true)
$PB = $assembly.GetType('AgentAutoResume.PersistentBridge', $true)
$BT = $assembly.GetType('AgentAutoResume.Bridge', $true)
$J = $assembly.GetType('AgentAutoResume.Json', $true)
$utf8 = New-Object Text.UTF8Encoding $false
function Read($name) { return [IO.File]::ReadAllText((Join-Path $env:CAR_WORK $name), $utf8) }
function Parse([string]$text) { return ,$J.GetMethod('Parse', $flags).Invoke($null, [object[]]@($text)) }
function Call($form, $name, $arguments) {
    $given = New-Object 'object[]' $arguments.Count
    for ($i = 0; $i -lt $arguments.Count; $i++) {
        $value = $arguments[$i]
        if ($null -ne $value -and $value -is [psobject]) { $value = $value.PSObject.BaseObject }
        $given[$i] = $value
    }
    return $FormType.GetMethod($name, $flags).Invoke($form, $given)
}
function Field($form, $name) { return $FormType.GetField($name, $flags).GetValue($form) }
function Settle($form) {
    $clock = [Diagnostics.Stopwatch]::StartNew()
    do { [Windows.Forms.Application]::DoEvents(); Start-Sleep -Milliseconds 10 }
    while (([int](Field $form 'busy') -gt 0 -or [bool](Field $form 'starting') -or [bool](Field $form 'readingFailure') -or [int]$PB.GetProperty('InFlight', $flags).GetValue((Field $form 'bridge'), $null) -gt 0) -and $clock.ElapsedMilliseconds -lt 30000)
    $clock.Restart()
    do { [Windows.Forms.Application]::DoEvents(); Start-Sleep -Milliseconds 10 } while ($clock.ElapsedMilliseconds -lt 250)
    do { [Windows.Forms.Application]::DoEvents(); Start-Sleep -Milliseconds 10 }
    while (([int](Field $form 'busy') -gt 0 -or [bool](Field $form 'starting') -or [bool](Field $form 'readingFailure') -or [int]$PB.GetProperty('InFlight', $flags).GetValue((Field $form 'bridge'), $null) -gt 0) -and $clock.ElapsedMilliseconds -lt 30000)
}
$make = $FormType.GetConstructor($flags, $null, [type[]]@($PB, [Collections.Generic.Dictionary[string,object]], [Drawing.Font]), $null)
$stateDir = $env:CAR_FAKE_STATE
$askedPath = Join-Path $stateDir 'asked.txt'
$enteredFlag = Join-Path $stateDir 'update_entered.flag'
$delayFlag = Join-Path $stateDir 'delay_update.flag'
$runningFile = Join-Path $stateDir 'running.txt'
$startOkFile = Join-Path $stateDir 'start_ok.txt'
$stopOkFile = Join-Path $stateDir 'stop_ok.txt'

function NewWin([string]$initialRunning) {
    [IO.File]::WriteAllText($runningFile, $initialRunning, $utf8)
    [IO.File]::WriteAllText($startOkFile, 'true', $utf8)
    [IO.File]::WriteAllText($stopOkFile, 'true', $utf8)
    foreach ($flagPath in @($askedPath, $enteredFlag, $delayFlag)) { if (Test-Path $flagPath) { Remove-Item $flagPath -Force } }
    $bridge = $BT.GetConstructors($flags)[0].Invoke([object[]]@($env:CAR_HOME))
    $persistent = $PB.GetConstructors($flags)[0].Invoke([object[]]@($env:CAR_HOME, $bridge))
    $form = $make.Invoke([object[]]@($persistent.PSObject.BaseObject, (Parse (Read 'strings-en.json')), [Drawing.SystemFonts]::MessageBoxFont))
    $form.StartPosition = 'Manual'
    $form.Location = New-Object Drawing.Point -4000, -4000
    $form.ShowInTaskbar = $false
    $form.Show()
    [Windows.Forms.Application]::DoEvents()
    $snapText = Read ($initialRunning + '.json')
    Call $form 'ApplySnapshot' @((Parse $snapText)) | Out-Null
    Call $form 'BuildEditors' @((Parse (Read 'schema.json')), (Parse (Read 'settings.json'))) | Out-Null
    Call $form 'ShowPage' @('settings') | Out-Null
    Settle $form
    foreach ($flagPath in @($askedPath, $enteredFlag)) { if (Test-Path $flagPath) { Remove-Item $flagPath -Force } }
    return $form
}

function CloseWin($form) {
    try { $PB.GetMethod('Stop', $flags).Invoke((Field $form 'bridge'), [object[]]@()) | Out-Null } catch {}
    $form.Close()
    $form.Dispose()
}

$dialogs = New-Object 'Collections.Generic.List[string]'
$cb = [Func[string, string, bool]]{ param($text, $affirm) $dialogs.Add([string]$text); return $true }
$FormType.GetField('DialogAnswers', $flags).SetValue($null, $cb)
$out = @{}
try {
    # 1. External stop during Save when only codex_enabled changed -> must NOT restart watcher.
    $form = NewWin 'true'
    $ed = Field $form 'editors'
    $ed['codex_enabled'].Checked = $false
    [IO.File]::WriteAllText($delayFlag, '1', $utf8)
    Call $form 'Save' @() | Out-Null
    $sw = [Diagnostics.Stopwatch]::StartNew()
    while (-not (Test-Path $enteredFlag) -and $sw.ElapsedMilliseconds -lt 5000) { [Windows.Forms.Application]::DoEvents(); Start-Sleep -Milliseconds 10 }
    [IO.File]::WriteAllText($runningFile, 'false', $utf8)
    Call $form 'ApplyStatus' @((Parse '{"watcher_running":false,"enabled":true,"startup_enabled":false}'), $null) | Out-Null
    Remove-Item $delayFlag -Force
    Settle $form
    $asked = if (Test-Path $askedPath) { @([IO.File]::ReadAllLines($askedPath) | Where-Object { $_ -ne '' }) } else { @() }
    $out.race_stop = @{ asked = $asked; watcher = [bool]$ed['__watcher'].Checked; dirty = [bool](Call $form 'Dirty' @()) }
    CloseWin $form

    # 2. External start during Save when only codex_enabled changed -> must NOT stop watcher.
    $form = NewWin 'false'
    $ed = Field $form 'editors'
    $ed['codex_enabled'].Checked = $false
    [IO.File]::WriteAllText($delayFlag, '1', $utf8)
    Call $form 'Save' @() | Out-Null
    $sw = [Diagnostics.Stopwatch]::StartNew()
    while (-not (Test-Path $enteredFlag) -and $sw.ElapsedMilliseconds -lt 5000) { [Windows.Forms.Application]::DoEvents(); Start-Sleep -Milliseconds 10 }
    [IO.File]::WriteAllText($runningFile, 'true', $utf8)
    Call $form 'ApplyStatus' @((Parse '{"watcher_running":true,"enabled":true,"startup_enabled":false}'), $null) | Out-Null
    Remove-Item $delayFlag -Force
    Settle $form
    $asked = if (Test-Path $askedPath) { @([IO.File]::ReadAllLines($askedPath) | Where-Object { $_ -ne '' }) } else { @() }
    $out.race_start = @{ asked = $asked; watcher = [bool]$ed['__watcher'].Checked; dirty = [bool](Call $form 'Dirty' @()) }
    CloseWin $form

    # 3. RefreshFailure on Settings updates clean master switch + agents and keeps unsaved move.
    $form = NewWin 'true'
    $ed = Field $form 'editors'
    [IO.File]::WriteAllText($runningFile, 'false', $utf8)
    Call $form 'RefreshFailure' @() | Out-Null
    Settle $form
    $cleanState = @{ watcher = [bool]$ed['__watcher'].Checked; codex = [bool]$ed['codex_enabled'].Enabled; ag = [bool]$ed['antigravity_enabled'].Enabled; dirty = [bool](Call $form 'Dirty' @()) }
    $ed['__watcher'].Checked = $true
    [IO.File]::WriteAllText($runningFile, 'false', $utf8)
    Call $form 'RefreshFailure' @() | Out-Null
    Settle $form
    $dirtyState = @{ watcher = [bool]$ed['__watcher'].Checked; codex = [bool]$ed['codex_enabled'].Enabled; dirty = [bool](Call $form 'Dirty' @()) }
    $out.refresh_failure = @{ clean = $cleanState; dirty = $dirtyState }
    CloseWin $form

    # 4a. Partial success: update ok + start-watcher fails -> specific note, dirty=true.
    $dialogs.Clear()
    $form = NewWin 'false'
    $ed = Field $form 'editors'
    $ed['__watcher'].Checked = $true
    [IO.File]::WriteAllText($startOkFile, 'false', $utf8)
    Call $form 'Save' @() | Out-Null
    Settle $form
    $out.start_failed = @{ detail = [string](Field $form 'detail').Text; dirty = [bool](Call $form 'Dirty' @()); dialogs = @($dialogs.ToArray()) }
    CloseWin $form

    # 4b. Partial success: update ok + stop-watcher fails -> specific note, dirty=true, no "Could not save.".
    $dialogs.Clear()
    $form = NewWin 'true'
    $ed = Field $form 'editors'
    $ed['__watcher'].Checked = $false
    [IO.File]::WriteAllText($stopOkFile, 'false', $utf8)
    Call $form 'Save' @() | Out-Null
    Settle $form
    $out.stop_failed = @{ detail = [string](Field $form 'detail').Text; dirty = [bool](Call $form 'Dirty' @()); dialogs = @($dialogs.ToArray()) }
    CloseWin $form
}
finally {
    $FormType.GetField('DialogAnswers', $flags).SetValue($null, $null)
}
[IO.File]::WriteAllText((Join-Path $env:CAR_WORK 'result.json'), ($out | ConvertTo-Json -Depth 6 -Compress), $utf8)
"""


@unittest.skipUnless(CSC.is_file() and POWERSHELL.is_file(), "needs the in-box C# compiler and Windows PowerShell")
class WatcherSaveAndRefreshTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        work = Path(cls.folder.name)
        exe = compile_window(work)
        home = work / "home"
        (home / "runtime").mkdir(parents=True)
        (home / "app" / "src").mkdir(parents=True)
        state = work / "fake_state"
        state.mkdir(parents=True)
        source = work / "fake.cs"
        source.write_text(SAVE_FAKE, encoding="utf-8")
        subprocess.run([str(CSC), "/nologo", "/target:exe", "/out:" + str(home / "runtime" / "python.exe"), str(source)],
                       check=True, capture_output=True, timeout=300, creationflags=NO_WINDOW)
        (work / "schema.json").write_text(json.dumps(settings.describe(), ensure_ascii=False), encoding="utf-8")
        (work / "settings.json").write_text(json.dumps(settings.defaults(), ensure_ascii=False), encoding="utf-8")
        (work / "strings-en.json").write_text(json.dumps(reply("en"), ensure_ascii=False), encoding="utf-8")
        for flag, fname in ((True, "true"), (False, "false")):
            snap = fullest_snapshot(time.time())
            snap["status"]["watcher_running"] = flag
            snap["status"]["startup_enabled"] = False
            (work / (fname + ".json")).write_text(json.dumps(snap, ensure_ascii=False), encoding="utf-8")
        cls.answer = run_probe(SAVE_PROBE, work, 600, CAR_EXE=str(exe), CAR_HOME=str(home), CAR_FAKE_STATE=str(state))
        cls.english = l10n._read("en")

    @classmethod
    def tearDownClass(cls):
        cls.folder.cleanup()

    def test_external_stop_or_start_during_save_does_not_revert_watcher_when_switch_was_untouched(self):
        stop = self.answer["race_stop"]
        self.assertNotIn("start-watcher", stop["asked"])
        self.assertFalse(stop["watcher"])
        self.assertFalse(stop["dirty"])

        start = self.answer["race_start"]
        self.assertNotIn("stop-watcher", start["asked"])
        self.assertTrue(start["watcher"])
        self.assertFalse(start["dirty"])

    def test_refresh_failure_on_settings_updates_clean_watcher_and_preserves_unsaved_move(self):
        clean = self.answer["refresh_failure"]["clean"]
        self.assertFalse(clean["watcher"])
        self.assertFalse(clean["codex"])
        self.assertFalse(clean["ag"])
        self.assertFalse(clean["dirty"])

        dirty = self.answer["refresh_failure"]["dirty"]
        self.assertTrue(dirty["watcher"])
        self.assertTrue(dirty["codex"])
        self.assertTrue(dirty["dirty"])

    def test_partial_save_failure_when_watcher_start_or_stop_fails_reports_specific_note(self):
        start_failed = self.answer["start_failed"]
        self.assertEqual(start_failed["detail"], self.english["settings.watcher_start_failed"])
        self.assertTrue(start_failed["dirty"])
        self.assertTrue(any(self.english["start.failed"] in text for text in start_failed["dialogs"]))

        stop_failed = self.answer["stop_failed"]
        self.assertEqual(stop_failed["detail"], self.english["settings.watcher_stop_failed"])
        self.assertTrue(stop_failed["dirty"])
        self.assertFalse(any(self.english["settings.save_failed"] in text for text in stop_failed["dialogs"]))
        self.assertTrue(any("fake stop failed" in text for text in stop_failed["dialogs"]))


if __name__ == "__main__":
    unittest.main()
