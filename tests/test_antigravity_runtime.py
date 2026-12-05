"""Multi-home runtime, isolation, control-plane labels, and MCP boundary tests for Antigravity."""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

_HERE = str(Path(__file__).resolve().parent)
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from antigravitysim import BASE, RESET, AntigravityHome, quota_error_info  # noqa: E402
from codex_auto_resume import cli, config, control, controlcli, diagnostics, homes as configured_homes, notifier, rescan  # noqa: E402
from codex_auto_resume.antigravity import history as ag_history, protobuf_lite as pb  # noqa: E402
from codex_auto_resume.app import App, EXIT_ERROR, EXIT_OK  # noqa: E402
from codex_auto_resume.mcp.server import ControlError, Server  # noqa: E402
from codex_auto_resume.mcp.tools import settings_schema  # noqa: E402
from codex_auto_resume.runtime.homes import Homes  # noqa: E402
from codex_auto_resume.store import Store  # noqa: E402

T1 = "11111111-1111-7111-8111-111111111111"
E1 = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"


class AntigravityRuntimeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.home = self.base / "app-home"
        self.codex = self.base / "codex-home"
        self.codex.mkdir(parents=True, exist_ok=True)
        self.ag_root = self.base / "ag-root"
        self.ag_desktop = self.ag_root / "antigravity"
        self.ag_cli = self.ag_root / "antigravity-cli"
        self.d_home = AntigravityHome(self.ag_desktop, kind="desktop")
        self.c_home = AntigravityHome(self.ag_cli, kind="cli")
        self.paths = config.Paths(self.home)
        self.paths.ensure()
        with Store(self.paths.state_dir, migrate=True, check=True) as store:
            store.set_enabled(True, BASE - 10)
        toast_guard = patch.object(notifier, "deliver", return_value=(False, False))
        toast_guard.start()
        self.addCleanup(toast_guard.stop)

    def test_mcp_excludes_antigravity_enabled_and_masks_agy_exe(self):
        props = settings_schema()["properties"]
        self.assertNotIn("antigravity_enabled", props)
        self.assertNotIn("agy_exe", props)
        ctrl = control.Control(self.paths)
        srv = Server(ctrl)
        with self.assertRaises(ControlError):
            srv._tool_update_settings({"antigravity_enabled": False})
        ctrl.update_settings({"agy_exe": r"C:\Users\ExampleUser\agy\bin\agy.exe"})
        status = srv._tool_get_status({})
        self.assertEqual(status["structuredContent"]["settings"]["agy_exe"], "<set>")

    def test_run_once_succeeds_with_antigravity_when_codex_missing_and_respects_disable(self):
        self.d_home.add_conversation(T1, workspace_uri="file:///d%3A/Repo/ProjOne", project_id="proj-ag")
        self.d_home.add_user_step(T1, 0, "go", created_at=BASE, execution_id=E1)
        self.d_home.add_error_step(T1, 1, error_code=429, rpc_error_details=tuple(quota_error_info(RESET)), created_at=BASE + 2)

        with patch.dict(os.environ, {
            "LOCALAPPDATA": str(self.base / "no-codex"),
            "CODEX_HOME": str(self.codex),
            "CODEX_AR_ANTIGRAVITY_ROOT": str(self.ag_root),
        }):
            app = App(self.paths, codex_home=self.codex, antigravity_root=self.ag_root, enable_logging=False)
            app._home_lock = type("L", (), {"held": True, "identity": ("vol", 1)})()
            homes = Homes(app)
            app._homes = homes
            with Store(self.paths.state_dir, migrate=False, check=True) as store:
                homes.sync(store)
                self.assertEqual(len(homes.runs), 2)
                self.assertTrue(homes.has_active_antigravity())
                # Heartbeat preserves <= 4 Codex homes limit
                self.assertIsNone(homes.heartbeat())

                homes.tick()
                rows = store.all_records()
                self.assertEqual(len(rows), 1)
                self.assertEqual(rows[0]["home_key"], configured_homes.key(str(self.ag_desktop)))

                # Control + CombinedSource displays badge & project label safely
                ctrl = control.Control(self.paths)
                pending = ctrl.list_pending(source=ag_history.attach_labels(None, explicit_root=self.ag_root))
                self.assertEqual(len(pending), 1)
                self.assertEqual(pending[0]["home"], "Antigravity")
                self.assertEqual(pending[0]["project"], "proj-ag")
                self.assertEqual(pending[0]["cwd_basename"], "ProjOne")

                # Temporary folder disappearance does NOT cancel waiting records as home_removed
                shutil.rmtree(self.ag_cli)
                homes.sync(store)
                self.assertEqual(store.get(rows[0]["interruption_id"])["state"], "waiting_reset")

                # Turning antigravity_enabled OFF DOES cancel waiting Antigravity records cleanly
                ctrl.update_settings({"antigravity_enabled": False})
                app.settings = store_settings = ctrl.get_settings()
                self.assertFalse(store_settings["antigravity_enabled"])
                homes.sync(store)
                self.assertEqual(store.get(rows[0]["interruption_id"])["state"], "cancelled")
                self.assertEqual(store.get(rows[0]["interruption_id"])["last_error"], "home_removed")
                homes.close()

    def test_watchloop_once_exit_code_with_and_without_antigravity(self):
        with patch.dict(os.environ, {
            "LOCALAPPDATA": str(self.base / "no-codex"),
            "CODEX_HOME": str(self.codex),
            config.ENV_HOME: str(self.home),
            "CODEX_AR_ANTIGRAVITY_ROOT": str(self.ag_root),
        }):
            app = App(self.paths, antigravity_root=self.ag_root, enable_logging=False)
            self.assertEqual(app.run(once=True), EXIT_OK)

        # With Antigravity disabled and no Codex engine, run --once fails closed as before
        control.Control(self.paths).update_settings({"antigravity_enabled": False})
        with patch.dict(os.environ, {
            "LOCALAPPDATA": str(self.base / "no-codex"),
            "CODEX_HOME": str(self.codex),
            config.ENV_HOME: str(self.home),
            "CODEX_AR_ANTIGRAVITY_ROOT": str(self.ag_root),
        }):
            app2 = App(self.paths, antigravity_root=self.ag_root, enable_logging=False)
            self.assertEqual(app2.run(once=True), EXIT_ERROR)

    def test_six_homes_four_codex_and_two_antigravity_heartbeat_stays_at_four(self):
        extra_codex = []
        for idx in range(configured_homes.MAX_EXTRA):
            p = self.base / f"codex-extra-{idx}"
            p.mkdir(parents=True, exist_ok=True)
            extra_codex.append({"path": str(p), "alias": f"c{idx}"})
        fake_exe = self.base / "codex.exe"
        fake_exe.write_bytes(b"MZ")
        ctrl = control.Control(self.paths)
        with patch.object(configured_homes, "problem", return_value=None):
            ctrl.update_settings({"codex_homes": extra_codex})
        with patch.dict(os.environ, {
            "LOCALAPPDATA": str(self.base / "no-codex"),
            "CODEX_HOME": str(self.codex),
            "CODEX_AR_ANTIGRAVITY_ROOT": str(self.ag_root),
        }):
            app = App(self.paths, codex_home=self.codex, antigravity_root=self.ag_root, enable_logging=False)
            app._home_lock = type("L", (), {"held": True, "identity": ("vol", 1)})()
            homes = Homes(app)
            app._homes = homes
            with patch.object(homes, "_codex_exe", return_value=fake_exe), \
                 patch.object(configured_homes, "problem", return_value=None), \
                 patch.object(app, "home_backend", side_effect=lambda p, e: type("B", (), {"codex_exe": e, "app_identity": lambda *_: None})()), \
                 patch.object(app, "home_engine", side_effect=lambda *a, **kw: type("E", (), {"retiring": False, "tick": lambda *_: None, "watch_needed": lambda *_: False, "watch": lambda *_: None, "apply_policy": lambda *_: None})()), \
                 Store(self.paths.state_dir, migrate=False, check=True) as store:
                homes.sync(store)
                self.assertEqual(len(homes.runs), 5)  # 3 extra Codex + 2 Antigravity = 5 extra (+ 1 primary = 6 total)
                hb = homes.heartbeat()
                self.assertIsNotNone(hb)
                self.assertEqual(len(hb), 4)  # Heartbeat strictly reports <= MAX_HOMES (4) Codex homes
                homes.close()

    def test_diagnostics_masks_agy_exe_and_afterwork_and_disabled_gating(self):
        from codex_auto_resume import checkup

        secret_exe = r"C:\Users\ExampleUser\agy\bin\agy.exe"
        ctrl = control.Control(self.paths)
        ctrl.update_settings({"agy_exe": secret_exe})
        with patch.dict(os.environ, {"LOCALAPPDATA": str(self.base / "no-codex"), "CODEX_HOME": str(self.codex)}):
            bundle = diagnostics.collect(ctrl)
        self.assertEqual(bundle["settings"]["agy_exe"], "<set>")
        self.assertNotIn("ExampleUser", json.dumps(bundle))

        # Busy CLI home + idle Desktop home must report running=1 via afterwork_engine()
        self.c_home.add_conversation(T1, project_id="proj-cli")
        self.c_home.add_user_step(T1, 0, "still running", status=pb.STEP_STATUS_RUNNING, created_at=BASE, execution_id=E1)
        with patch.dict(os.environ, {
            "LOCALAPPDATA": str(self.base / "no-codex"),
            "CODEX_HOME": str(self.codex),
            "CODEX_AR_ANTIGRAVITY_ROOT": str(self.ag_root),
        }):
            app = App(self.paths, codex_home=self.codex, antigravity_root=self.ag_root, enable_logging=False)
            app._home_lock = type("L", (), {"held": True, "identity": ("vol", 1)})()
            homes = Homes(app)
            app._homes = homes
            with Store(self.paths.state_dir, migrate=False, check=True) as store:
                homes.sync(store)
                aw_eng = homes.afterwork_engine(None)
                self.assertIsNotNone(aw_eng)
                act = aw_eng.activity([T1])
                self.assertTrue(act["history"])
                self.assertEqual(act["running"], 1)
                homes.close()

        # Disabling antigravity_enabled stops control/checkup/rescan readers from opening Antigravity homes
        ctrl.update_settings({"antigravity_enabled": False})
        with patch.object(ag_history, "discover_sources", side_effect=AssertionError("must not discover when disabled")), \
             patch.object(ag_history, "attach_labels", side_effect=AssertionError("must not attach labels when disabled")):
            with patch.dict(os.environ, {"LOCALAPPDATA": str(self.base / "no-codex"), "CODEX_HOME": str(self.codex)}):
                self.assertEqual(len(checkup.sources_for(ctrl)), 1)
                self.assertEqual(list(rescan.sources_for(ctrl)), [""])
                controlcli._labels(ctrl)

    def test_codex_disabled_skips_codex_engine_and_homes_while_antigravity_runs(self):
        extra_codex = self.base / "extra-codex"
        extra_codex.mkdir(parents=True, exist_ok=True)
        (extra_codex / "state_5.sqlite").write_bytes(b"")
        self.d_home.add_conversation(T1, workspace_uri="file:///d%3A/Repo/ProjOne", project_id="proj-ag")
        self.d_home.add_user_step(T1, 0, "go", created_at=BASE, execution_id=E1)
        self.d_home.add_error_step(T1, 1, error_code=429, rpc_error_details=tuple(quota_error_info(RESET)), created_at=BASE + 2)

        ctrl = control.Control(self.paths)
        with patch.object(configured_homes, "problem", return_value=None):
            ctrl.update_settings({"codex_enabled": False, "codex_homes": [{"path": str(extra_codex), "alias": "c0"}]})

        with patch.dict(os.environ, {
            "LOCALAPPDATA": str(self.base / "no-codex"),
            "CODEX_HOME": str(self.codex),
            "CODEX_AR_ANTIGRAVITY_ROOT": str(self.ag_root),
        }):
            # `_labels()` skips Codex LocalSource cleanly when codex_enabled=False
            with patch.object(controlcli, "LocalSource",
                              side_effect=AssertionError("must not read Codex when codex_enabled=False")):
                source = controlcli._labels(ctrl)
            self.assertIsNotNone(source)

            app = App(self.paths, codex_home=self.codex, antigravity_root=self.ag_root, enable_logging=False)
            self.assertEqual(app.run(once=True), EXIT_OK)

            app2 = App(self.paths, codex_home=self.codex, antigravity_root=self.ag_root, enable_logging=False)
            app2._home_lock = type("L", (), {"held": True, "identity": ("vol", 1)})()
            homes = Homes(app2)
            app2._homes = homes
            with Store(self.paths.state_dir, migrate=False, check=True) as store:
                try:
                    homes.sync(store)
                    # Only Antigravity homes run when codex_enabled=False; extra Codex homes are skipped and no Codex heartbeat exists
                    expected_keys = {
                        configured_homes.key(str(self.ag_desktop)),
                        configured_homes.key(str(self.ag_cli)),
                    }
                    self.assertEqual(set(homes.runs), expected_keys)
                    self.assertIsNone(homes.heartbeat())
                    homes.tick()
                    rows = store.all_records()
                    self.assertEqual(len(rows), 1)
                    with patch.object(controlcli, "LocalSource",
                                      side_effect=AssertionError("must not read Codex when codex_enabled=False")):
                        pending = ctrl.list_pending(source=controlcli._labels(ctrl))
                    self.assertEqual(len(pending), 1)
                    self.assertEqual(pending[0]["home"], "Antigravity")
                    self.assertEqual(pending[0]["project"], "proj-ag")
                finally:
                    homes.close()

    def test_antigravity_homes_validation_masking_restore_and_mcp_exclusions(self):
        from codex_auto_resume import antigravity_homes

        props = settings_schema()["properties"]
        for excluded in ("codex_enabled", "antigravity_enabled", "antigravity_homes", "antigravity_auto_discover"):
            with self.subTest(excluded=excluded):
                self.assertNotIn(excluded, props)

        ctrl = control.Control(self.paths)
        srv = Server(ctrl)
        for blocked in (
            {"codex_enabled": False},
            {"antigravity_enabled": False},
            {"antigravity_auto_discover": False},
            {"antigravity_homes": []},
        ):
            with self.assertRaises(ControlError):
                srv._tool_update_settings(blocked)

        custom_ag = self.base / "custom-ag-secret"
        AntigravityHome(custom_ag, kind="desktop")
        empty_dir = self.base / "not-ag-home"
        empty_dir.mkdir(parents=True, exist_ok=True)
        extra_codex = self.base / "extra-codex-keep"
        extra_codex.mkdir(parents=True, exist_ok=True)

        # Missing/non-state folder and duplicate paths are refused
        with self.assertRaises(Exception):
            ctrl.update_settings({"antigravity_homes": [{"path": str(empty_dir), "alias": "BadAG"}]})
        with self.assertRaises(Exception):
            ctrl.update_settings({"antigravity_homes": [
                {"path": str(custom_ag), "alias": "OneAG"},
                {"path": str(custom_ag), "alias": "TwoAG"},
            ]})

        # Duplicate against auto-discovered home is refused when auto-discovery sees it
        with patch.dict(os.environ, {"CODEX_AR_ANTIGRAVITY_ROOT": str(self.ag_root)}):
            with self.assertRaises(Exception):
                ctrl.update_settings({"antigravity_homes": [{"path": str(self.ag_desktop), "alias": "DupDefault"}]})

        with patch.object(configured_homes, "problem", return_value=None):
            ctrl.update_settings({
                "codex_homes": [{"path": str(extra_codex), "alias": "KeepCodex"}],
                "antigravity_homes": [{"path": str(custom_ag), "alias": "SecretWorkAG"}],
                "codex_enabled": False,
                "antigravity_auto_discover": False,
            })

        with patch.dict(os.environ, {"LOCALAPPDATA": str(self.base / "no-codex"), "CODEX_HOME": str(self.codex)}):
            bundle = diagnostics.collect(ctrl)
        self.assertEqual(bundle["settings"]["antigravity_homes"], 1)
        dumped = json.dumps(bundle)
        self.assertNotIn("custom-ag-secret", dumped)
        self.assertNotIn("SecretWorkAG", dumped)

        # restore_defaults() preserves both codex_homes and antigravity_homes while resetting flags
        with patch.object(configured_homes, "problem", return_value=None), \
             patch.object(antigravity_homes, "problem", return_value=None):
            restored = ctrl.restore_defaults()
        self.assertIs(restored["codex_enabled"], True)
        self.assertIs(restored["antigravity_auto_discover"], True)
        self.assertEqual(len(restored["codex_homes"]), 1)
        self.assertEqual(len(restored["antigravity_homes"]), 1)
        self.assertEqual(restored["antigravity_homes"][0]["alias"], "SecretWorkAG")

    def test_antigravity_status_bridge_command_and_waiting_home_state(self):
        from codex_auto_resume.antigravity import compat as ag_compat

        fake_agy = self.base / "bin" / "agy.exe"
        fake_agy.parent.mkdir(parents=True, exist_ok=True)
        fake_agy.write_bytes(b"MZ")
        ctrl = control.Control(self.paths)
        ctrl.update_settings({"agy_exe": str(fake_agy)})

        with patch("codex_auto_resume.antigravity.compat.discover_homes",
                   return_value=[(self.ag_desktop, "Antigravity"), (self.ag_cli, "Antigravity CLI")]), \
             patch("codex_auto_resume.antigravity.compat.pairing.pair_home", return_value=None):
            reply = controlcli.dispatch(ctrl, "antigravity-status", {"live": False})
            self.assertIs(reply["ok"], True)
            ag = reply["antigravity"]
            self.assertEqual(ag["engine_state"], "compatible")
            self.assertEqual(ag["overall"], "COMPATIBLE")
            self.assertIs(ag["auto_discover"], True)
            self.assertEqual(ag["server_state"], "offline_cli")
            self.assertEqual([h["state"] for h in ag["homes"]], ["waiting", "waiting"])
            self.assertEqual(ag["capabilities"]["ag_home_history"]["state"], "COMPATIBLE")

            completed = type("CP", (), {"stdout": "1.2.3\n", "stderr": "", "returncode": 0})()
            with patch("codex_auto_resume.antigravity.compat.pairing.pair_home",
                       return_value={"pid": 1, "port": 2}), \
                 patch.object(ag_compat.subprocess, "run", return_value=completed):
                live_reply = controlcli.dispatch(ctrl, "antigravity-status", {"live": True})
            live_ag = live_reply["antigravity"]
            self.assertIs(live_ag["live"], True)
            self.assertIs(live_ag["cli_found"], True)
            self.assertEqual(live_ag["cli_version"], "1.2.3")
            self.assertEqual(live_ag["server_state"], "matched")
            self.assertEqual(live_ag["engine_state"], "checked")
            self.assertEqual(live_ag["overall"], "CHECKED")
            self.assertEqual(live_ag["capabilities"]["ag_usage_probe"]["state"], "CHECKED")

            # Live check without paired daemon but with agy.exe -> CHECKED with reason="cli_usage"
            with patch("codex_auto_resume.antigravity.compat.pairing.pair_home", return_value=None), \
                 patch.object(ag_compat.subprocess, "run", return_value=completed):
                cli_live = controlcli.dispatch(ctrl, "antigravity-status", {"live": True})["antigravity"]
            self.assertEqual(cli_live["server_state"], "offline_cli")
            self.assertEqual(cli_live["capabilities"]["ag_usage_probe"]["state"], "CHECKED")
            self.assertEqual(cli_live["capabilities"]["ag_usage_probe"]["reason"], "cli_usage")

            ctrl.update_settings({"antigravity_enabled": False})
            off_reply = controlcli.dispatch(ctrl, "antigravity-status", {"live": False})
            off_ag = off_reply["antigravity"]
            self.assertIs(off_ag["enabled"], False)
            self.assertEqual(off_ag["engine_state"], "disabled")
            self.assertEqual(off_ag["server_state"], "disabled")
            self.assertEqual([h["state"] for h in off_ag["homes"]], ["disabled", "disabled"])

    def test_antigravity_only_watcher_ticks_plug_errand_without_codex_engine(self):
        from codex_auto_resume.domain.plug import DEFER, Point

        class FakeErrand:
            def __init__(self, ran):
                self.ran = ran

            def run(self, guard):
                with guard():
                    self.ran.append("errand")

        class FakePlug:
            null = False

            def __init__(self):
                self.calls = []
                self.ran = []

            def wants(self, point):
                return point == Point.RESIDENT

            def tick(self, view):
                self.calls.append(("tick", bool(view.now)))
                return FakeErrand(self.ran)

            def resident(self, view):
                self.calls.append(("resident", bool(view.now)))
                return DEFER

        with patch.dict(os.environ, {
            "LOCALAPPDATA": str(self.base / "no-codex"),
            "CODEX_HOME": str(self.codex),
            "CODEX_AR_ANTIGRAVITY_ROOT": str(self.ag_root),
        }):
            app = App(self.paths, codex_home=self.codex, antigravity_root=self.ag_root, enable_logging=False)
            fake_plug = FakePlug()
            app._plug = fake_plug
            with Store(self.paths.state_dir, migrate=False, check=True) as store:
                app._tick_plug_without_codex(store)
                self.assertEqual(fake_plug.calls, [("tick", True)])
                self.assertEqual(fake_plug.ran, ["errand"])

                store.set_enabled(False, BASE)
                app._tick_plug_without_codex(store)
                self.assertEqual(fake_plug.calls[-1], ("resident", True))

    def test_no_monitored_agents_enabled_reports_paused_and_tray_label(self):
        from codex_auto_resume import l10n
        from codex_auto_resume.ui import popup
        from codex_auto_resume.ui.tray import words as tray_words

        ctrl = control.Control(self.paths)
        status_on = ctrl.get_status()
        self.assertIs(status_on["agents_enabled"], True)

        ctrl.update_settings({"codex_enabled": False, "antigravity_enabled": False})
        status_off = ctrl.get_status()
        self.assertIs(status_off["agents_enabled"], False)
        running_off = dict(status_off, watcher_running=True, watcher={"running": True, "ticking": True, "engine_state": "verified"})
        self.assertEqual(popup.activity(running_off, [], BASE), "paused")
        self.assertEqual(popup.snapshot_activity({"enabled": True, "agents_enabled": False}, BASE), "paused")

        parts = tray_words.tooltip_parts(
            {"enabled": True, "agents_enabled": False, "waiting": 0, "running": 0},
            l10n.catalog("zh-CN"),
            BASE,
        )
        zh = l10n.catalog("zh-CN")
        self.assertEqual(parts["line"], [(zh["tray.no_agents"], False)])

        for flag in ("held", "unmatched", "blocked"):
            snap = {"enabled": True, "agents_enabled": False, "waiting": 1, "running": 0, flag: 1}
            attn_parts = tray_words.tooltip_parts(snap, zh, BASE)
            self.assertEqual(attn_parts["line"], [(zh["activity.attention"], False), (zh["tray.no_agents"], False)])
            self.assertEqual(popup.snapshot_activity(snap, BASE), "attention")

        for flag in ("held", "blocked"):
            paused_attn = {"enabled": False, "agents_enabled": False, "waiting": 1, "running": 0, flag: 1}
            self.assertEqual(
                tray_words.tooltip_parts(paused_attn, zh, BASE)["line"],
                [(zh["activity.attention"], False), (zh["tray.paused"], False)],
            )
            self.assertEqual(popup.snapshot_activity(paused_attn, BASE), "attention")

        paused_unmatched = {"enabled": False, "agents_enabled": False, "waiting": 1, "running": 0, "unmatched": 1}
        self.assertEqual(tray_words.tooltip_parts(paused_unmatched, zh, BASE)["line"], [(zh["tray.paused"], False)])
        self.assertEqual(popup.snapshot_activity(paused_unmatched, BASE), "paused")

        ctrl.update_settings({"antigravity_enabled": True})
        self.assertIs(ctrl.get_status()["agents_enabled"], True)


if __name__ == "__main__":
    unittest.main()
