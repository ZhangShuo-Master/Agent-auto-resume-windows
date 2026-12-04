"""Proactive Antigravity quota polling, persistence, and near-limit warnings in usage_meter."""
from __future__ import annotations

import json
import os
from pathlib import Path
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

import advancedcase as ac  # noqa: E402
from codex_auto_resume import config, control  # noqa: E402
from codex_auto_resume.domain.plug import DEFER, Point  # noqa: E402
from codex_auto_resume_advanced import statement, surfaces  # noqa: E402
from codex_auto_resume_advanced.registry import USAGE_METER, USAGE_PAUSE, USAGE_WRAP_UP  # noqa: E402
from codex_auto_resume_advanced.state import agmeter  # noqa: E402
from codex_auto_resume_advanced.vocabulary import Actor, ArmingState, OptionKey  # noqa: E402

ENGINE = ac.ENGINE


def codex_reply(five=40.0, week=20.0, *, reset_five=None, reset_week=None):
    now = int(ac.NOW)
    return {
        "rateLimitsByLimitId": {
            "codex": {
                "primary": {"usedPercent": five, "windowDurationMins": 300, "resetsAt": reset_five or now + 3600},
                "secondary": {"usedPercent": week, "windowDurationMins": 10080, "resetsAt": reset_week or now + 86400},
            },
            "premium": {
                "primary": {"usedPercent": 15.0, "windowDurationMins": 300, "resetsAt": reset_five or now + 3600},
            },
        }
    }


def ag_windows(gem_five=95.0, gem_week=30.0, third_five=45.0, *, gem_reset=None, third_reset=None):
    now = int(ac.NOW)
    return [
        {"bucket": "premium", "window": "primary", "used_percent": gem_five, "window_minutes": 300,
         "reset_at": gem_reset or now + 7200},
        {"bucket": "premium", "window": "secondary", "used_percent": gem_week, "window_minutes": 10080,
         "reset_at": now + 172800},
        {"bucket": "other", "window": "primary", "used_percent": third_five, "window_minutes": 300,
         "reset_at": third_reset or now + 7200},
    ]


class _FakeCodexSession:
    def __init__(self, payload):
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        return False

    def call(self, _method, _params=None):
        return self.payload


class AdvancedAntigravityMeterTests(ac.AdvancedCase):
    def setUp(self):
        super().setUp()
        self.paths.ensure()
        self.rt = self.runtime(USAGE_METER, USAGE_WRAP_UP, USAGE_PAUSE)
        self.rt.arming.catalogs = statement.CATALOGS
        self.codex_payload = codex_reply()
        self.app_open = True
        self.ag_calls = []
        self.ag_payload = ag_windows()
        code = self.rt._code_of(USAGE_METER)
        code._session = lambda: _FakeCodexSession(self.codex_payload)
        code._app_running = lambda: self.app_open
        code._antigravity_reader = self._read_ag

    def _read_ag(self):
        self.ag_calls.append(self.now)
        if isinstance(self.ag_payload, Exception):
            raise self.ag_payload
        return self.ag_payload

    def _arm(self, *capabilities):
        for capability in capabilities:
            definition = self.rt.registry.get(capability)
            also = [
                {
                    "capability": other,
                    "revision": self.rt.registry.get(other).revision,
                    "warnings": [str(w) for w in self.rt.arming.warnings(self.rt.registry.get(other))],
                    "engine_version": ENGINE,
                }
                for other in self.rt.registry.requires(capability)
                if self.rt.arming.current().get(other) != ArmingState.ARMED
            ]
            res = self.rt.arming.arm(
                capability,
                state="armed",
                revision=definition.revision,
                generation=self.rt.state.meta()["generation"],
                acknowledged_version=ENGINE,
                warnings=[str(w) for w in self.rt.arming.warnings(definition)],
                also=also or None,
                actor=Actor.DASHBOARD,
            )
            self.assertTrue(res["done"], res)
        self.rt.states(fresh=True)

    def _look(self):
        errand = self.rt.tick(None)
        if errand is not DEFER:
            errand.run(lambda: None)
        self.rt.states(fresh=True)
        return errand

    def test_polls_when_codex_app_closed_and_when_codex_disabled(self):
        self._arm("usage_meter")
        # 1) Codex enabled in settings, Codex app closed -> Antigravity still polls independently
        self.app_open = False
        self._look()
        self.assertEqual(len(self.ag_calls), 1)
        loaded = agmeter.load(self.paths.state_dir)
        self.assertEqual(loaded[("premium", 300)]["used_percent"], 95.0)

        # Antigravity does NOT re-poll at 10m even if Codex closed-retry ticks at 60s
        self.now += 10 * 60
        self._look()
        self.assertEqual(len(self.ag_calls), 1)

        # 2) Codex disabled in settings (with no Codex test seam) -> pure Antigravity tick returns DEFER until due
        code = self.rt._code_of(USAGE_METER)
        code._session = None
        code._app_running = None
        control.Control(self.paths).update_settings({"codex_enabled": False, "antigravity_enabled": True})
        self.assertIs(self._look(), DEFER)
        self.assertEqual(len(self.ag_calls), 1)

        # Unreadable response backs off by SKIP_WAIT before retrying
        self.now += 6 * 60
        self.ag_payload = None
        self._look()
        self.assertEqual(len(self.ag_calls), 2)
        self.now += 30
        self.assertIs(self._look(), DEFER)
        self.now += 35
        self.ag_payload = ag_windows(gem_five=96.0)
        self._look()
        self.assertEqual(len(self.ag_calls), 3)
        self.assertEqual(agmeter.load(self.paths.state_dir)[("premium", 300)]["used_percent"], 96.0)

    def test_sidecar_is_allowlisted_and_isolated_from_codex_buckets(self):
        self._arm("usage_meter")
        # Even when reader attaches extra forbidden fields, sidecar writes only numeric schema
        self.ag_payload = [
            {
                "bucket": "premium",
                "window_minutes": 300,
                "used_percent": 91.0,
                "reset_at": int(ac.NOW) + 3600,
                "email": "secret@example.com",
                "model": "gemini-3-pro",
                "account": "secret-account",
            }
        ]
        self._look()
        raw_text = agmeter.file_path(self.paths.state_dir).read_text(encoding="utf-8")
        self.assertNotIn("secret@example.com", raw_text)
        self.assertNotIn("gemini-3-pro", raw_text)
        self.assertNotIn("secret-account", raw_text)
        parsed = json.loads(raw_text)
        self.assertEqual(set(parsed[0].keys()),
                         {"bucket", "minutes", "used_percent", "reset_at", "read_at", "warned_reset_at", "warned_at"})

        # Codex's own premium/300 row in advanced.sqlite remains intact alongside Antigravity's
        codex_rows = self.rt.state.meter()
        self.assertEqual(codex_rows[("codex", 300)]["used_percent"], 40.0)
        self.assertEqual(codex_rows[("premium", 300)]["used_percent"], 15.0)
        ag_rows = agmeter.load(self.paths.state_dir)
        self.assertEqual(ag_rows[("premium", 300)]["used_percent"], 91.0)

    def test_emits_windows_and_once_per_reset_warnings_respecting_switches(self):
        self._arm("usage_meter")
        self.ag_payload = ag_windows(gem_five=88.0, gem_week=87.0, third_five=40.0)
        self._look()

        view = surfaces.meter_view(self.rt)["meter"]
        ag_shown = [w for w in view["windows"] if w.get("provider") == "antigravity"]
        self.assertEqual(len(ag_shown), 3)
        bands = {(w["bucket"], w["window_minutes"]): w["band"] for w in ag_shown}
        self.assertEqual(bands, {("premium", 300): "warn", ("premium", 10080): "warn", ("other", 300): "none"})

        ag_notices = [n for n in view["notices"] if n.get("provider") == "antigravity"]
        self.assertEqual({n["key"] for n in ag_notices}, {
            f"antigravity:premium:300:{int(ac.NOW) + 7200}",
            f"antigravity:premium:10080:{int(ac.NOW) + 172800}",
        })
        warned_at_first = agmeter.load(self.paths.state_dir)[("premium", 300)]["warned_at"]

        # Same reset window re-polled does NOT bump warned_at
        self.now += 16 * 60
        self.ag_payload = ag_windows(gem_five=92.0, gem_week=89.0, third_five=40.0)
        self._look()
        self.assertEqual(agmeter.load(self.paths.state_dir)[("premium", 300)]["warned_at"], warned_at_first)

        # Window switch off suppresses weekly warning for a new weekly reset
        res = self.rt.arming.set_option(
            "usage_meter",
            OptionKey.WINDOW_WEEKLY,
            2,
            generation=self.rt.state.meta()["generation"],
            actor=Actor.DASHBOARD,
        )
        self.assertTrue(res["done"])
        self.now += 16 * 60
        new_five_reset = int(self.now) + 18000
        self.ag_payload = [
            {"bucket": "premium", "window": "primary", "used_percent": 93.0, "window_minutes": 300,
             "reset_at": new_five_reset},
            {"bucket": "premium", "window": "secondary", "used_percent": 94.0, "window_minutes": 10080,
             "reset_at": int(self.now) + 250000},
        ]
        self._look()
        ag_after = agmeter.load(self.paths.state_dir)
        self.assertGreater(ag_after[("premium", 300)]["warned_at"], warned_at_first)
        self.assertEqual(ag_after[("premium", 10080)]["warned_reset_at"], int(ac.NOW) + 172800)

    def test_high_antigravity_usage_never_triggers_codex_pause_or_wrap_up(self):
        self._arm("usage_meter", "usage_wrap_up", "usage_pause")
        self.codex_payload = codex_reply(five=10.0, week=5.0)
        self.ag_payload = ag_windows(gem_five=99.0, gem_week=99.0, third_five=99.0)
        self._look()
        self._look()

        view = surfaces.meter_view(self.rt)["meter"]
        ag_bands = {(w["bucket"], w["window_minutes"]): w["band"]
                    for w in view["windows"] if w.get("provider") == "antigravity"}
        self.assertEqual(set(ag_bands.values()), {"warn"})
        record = {"interruption_id": ac.KEY, "thread_id": ac.THREAD}
        self.assertIs(self.rt.ask(Point.GATES, "usage", record, {}), DEFER)

    def test_disarm_all_off_and_disable_clear_sidecar_cleanly(self):
        self._arm("usage_meter")
        self._look()
        sidecar = agmeter.file_path(self.paths.state_dir)
        self.assertTrue(sidecar.is_file())

        self.rt.arming.disarm("usage_meter", actor=Actor.DASHBOARD)
        self.assertFalse(sidecar.exists())
        self.assertEqual(surfaces.meter_view(self.rt), {})

        # Re-arm, populate, then toggle antigravity_enabled=False -> next look clears sidecar & hides view
        self._arm("usage_meter")
        self.now += 16 * 60
        self._look()
        self.assertTrue(sidecar.is_file())
        control.Control(self.paths).update_settings({"antigravity_enabled": False})
        self.now += 16 * 60
        self._look()
        self.assertFalse(sidecar.exists())

        # Re-enable and verify all_off clears sidecar too
        control.Control(self.paths).update_settings({"antigravity_enabled": True})
        self.now += 16 * 60
        self._look()
        self.assertTrue(sidecar.is_file())
        self.rt.arming.all_off(actor=Actor.DASHBOARD)
        self.assertFalse(sidecar.exists())

    def test_target_discovery_respects_isolated_codex_home(self):
        from codex_auto_resume_advanced.codex import inuse

        meter = self.rt._code_of(USAGE_METER)
        meter._antigravity_reader = None
        meter._session = None
        meter._app_running = None
        inuse.tell(self.paths, self.home / "codex.exe", self.home / "isolated-codex")
        with mock.patch.dict(os.environ, {"LOCALAPPDATA": str(self.home / "no-ag")}):
            self.assertEqual(meter._antigravity_targets(), ([], None))
            self.assertFalse(meter._antigravity_enabled())


if __name__ == "__main__":
    unittest.main()
