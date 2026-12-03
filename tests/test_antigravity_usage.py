"""Unit tests for antigravity.usage normalization and agy usage subprocess safety."""
from __future__ import annotations

import json
from pathlib import Path
import subprocess
import unittest
from unittest.mock import patch

from codex_auto_resume.antigravity import usage as ag_usage
from codex_auto_resume.win.kernel import NO_WINDOW


def _sample_rpc(*, gemini_5h=0.9, gemini_weekly=0.8, p3_5h=0.5, p3_weekly=0.4):
    return {
        "groups": [
            {
                "label": "Gemini Models",
                "windows": [
                    {"bucketId": "gemini-5h", "window": "5h", "remainingFraction": gemini_5h,
                     "resetTime": "2026-12-03T18:00:00Z"},
                    {"bucketId": "gemini-weekly", "window": "weekly", "remainingFraction": gemini_weekly,
                     "resetTime": "2026-12-10T00:00:00Z"},
                ],
            },
            {
                "label": "Claude and GPT models",
                "windows": [
                    {"bucketId": "3p-5h", "window": "5h", "remainingFraction": p3_5h,
                     "resetTime": "2026-12-03T19:00:00Z"},
                    {"bucketId": "3p-weekly", "window": "weekly", "remainingFraction": p3_weekly,
                     "resetTime": "2026-12-11T00:00:00Z"},
                ],
            },
        ]
    }


class AntigravityUsageTests(unittest.TestCase):
    def test_parses_rpc_and_cli_shapes_into_domain_usage_windows(self):
        parsed = ag_usage.parse_usage(_sample_rpc(gemini_5h=0.75, gemini_weekly=0.5, p3_5h=0.25, p3_weekly=0.1))
        self.assertTrue(parsed["available"])
        self.assertEqual(len(parsed["windows"]), 4)
        by_key = {(w["bucket"], w["window"]): w for w in parsed["windows"]}
        self.assertEqual(by_key[("premium", "primary")]["used_percent"], 25.0)
        self.assertEqual(by_key[("premium", "primary")]["window_minutes"], 300)
        self.assertEqual(by_key[("other", "secondary")]["used_percent"], 90.0)
        self.assertEqual(by_key[("other", "secondary")]["window_minutes"], 10080)

        cli_shape = {
            "status": "SUCCESS",
            "command": {
                "name": "usage",
                "data": {
                    "groups": [
                        {
                            "name": "Gemini Models",
                            "buckets": [
                                {"id": "gemini-weekly", "window": "weekly", "remaining_fraction": 0.4, "reset_time": "2026-12-10T00:00:00Z"},
                                {"id": "gemini-5h", "window": "5h", "remaining_fraction": 0.85, "reset_time": "2026-12-03T18:00:00Z"},
                            ],
                        },
                        {
                            "name": "Claude and GPT models",
                            "buckets": [
                                {"id": "3p-weekly", "window": "weekly", "remaining_fraction": 0.5, "reset_time": "2026-12-11T00:00:00Z"},
                                {"id": "3p-5h", "window": "5h", "remaining_fraction": 1, "reset_time": "1970-01-01T00:00:00Z"},
                            ],
                        },
                    ]
                },
            },
        }
        parsed_cli = ag_usage.parse_usage(cli_shape)
        self.assertTrue(parsed_cli["available"])
        self.assertEqual(len(parsed_cli["windows"]), 4)
        self.assertIsNone(next(w for w in parsed_cli["windows"] if w["bucket"] == "other" and w["window"] == "primary")["reset_at"])

    def test_pool_exhaustion_and_reset_selection(self):
        # 5h Gemini exhausted while 3p still has capacity
        payload = _sample_rpc(gemini_5h=0.0, gemini_weekly=0.6, p3_5h=0.8, p3_weekly=0.9)
        all_pools = ag_usage.parse_usage(payload, pool=None)
        self.assertFalse(all_pools["available"])
        self.assertIsNotNone(all_pools["reset_at"])
        self.assertTrue(ag_usage.parse_usage(payload, pool="other")["available"])
        self.assertFalse(ag_usage.parse_usage(payload, pool="premium")["available"])

    def test_malformed_or_missing_payload_fails_closed(self):
        for bad in (None, {}, {"groups": []}, _sample_rpc(gemini_5h=float("nan")),
                    _sample_rpc(gemini_5h=1.5), _sample_rpc(gemini_5h="bad")):
            res = ag_usage.parse_usage(bad)
            self.assertIsNone(res["available"])

    def test_run_agy_usage_disables_telemetry_and_uses_no_window(self):
        captured = {}

        def fake_run(cmd, **kwargs):
            captured["cmd"] = cmd
            captured["kwargs"] = kwargs
            return subprocess.CompletedProcess(cmd, 0, json.dumps({"command": {"data": _sample_rpc()}}), "")

        with patch.object(ag_usage.subprocess, "run", side_effect=fake_run):
            out = ag_usage.run_agy_usage(Path(r"C:\fake\agy.exe"))
        self.assertIn("command", out)
        self.assertEqual(captured["kwargs"]["creationflags"], NO_WINDOW)
        self.assertIs(captured["kwargs"]["shell"], False)
        self.assertEqual(captured["kwargs"]["env"]["ANTIGRAVITY_DISABLE_TELEMETRY"], "1")

    def test_parses_desktop_rpc_client_model_configs_shape_and_aggregates_pools(self):
        rpc_payload = {
            "cascadeModelConfigData": {
                "clientModelConfigs": [
                    {
                        "label": "Gemini 2.5 Pro",
                        "modelOrAlias": {"model": "MODEL_PLACEHOLDER_M7", "alias": "gemini-2.5-pro"},
                        "quotaInfo": {"remainingFraction": 0.0, "resetTime": "2026-12-10T00:00:00Z"},
                    },
                    {
                        "label": "Gemini 2.5 Flash",
                        "modelOrAlias": {"model": "gemini-2.5-flash"},
                        "quotaInfo": {"remainingFraction": 0.8, "resetTime": "2026-12-09T00:00:00Z"},
                    },
                    {
                        "label": "Claude Sonnet 4",
                        "modelOrAlias": {"model": "claude-sonnet-4"},
                        "quotaInfo": {"remainingFraction": 0.6, "resetTime": "2026-12-03T19:00:00Z"},
                    },
                    {
                        "label": "BYOK Model",
                        "modelOrAlias": {"model": "custom"},
                    },
                ]
            }
        }
        all_pools = ag_usage.parse_usage(rpc_payload)
        self.assertFalse(all_pools["available"])
        self.assertIsNotNone(all_pools["reset_at"])
        self.assertTrue(ag_usage.parse_usage(rpc_payload, pool="other")["available"])
        self.assertFalse(ag_usage.parse_usage(rpc_payload, pool="premium")["available"])

        bad_rpc = {"cascadeModelConfigData": {"clientModelConfigs": [{"label": "Gemini", "quotaInfo": {"remainingFraction": "nan"}}]}}
        self.assertIsNone(ag_usage.parse_usage(bad_rpc)["available"])

    def test_absent_requested_pool_fails_closed_everywhere(self):
        gemini_only = {
            "groups": [
                {
                    "label": "Gemini Models",
                    "windows": [
                        {"bucketId": "gemini-5h", "window": "5h", "remainingFraction": 0.9, "resetTime": "2026-12-03T18:00:00Z"},
                    ],
                }
            ]
        }
        parsed = ag_usage.parse_usage(gemini_only, pool="other")
        self.assertIsNone(parsed["available"])
        self.assertEqual(parsed["reason"], "usage_unknown")

        full = ag_usage.parse_usage(gemini_only)
        self.assertTrue(full["available"])
        scoped = ag_usage.scope_reading(full, "other")
        self.assertIsNone(scoped["available"])
        self.assertEqual(scoped["reason"], "usage_unknown")


if __name__ == "__main__":
    unittest.main()
