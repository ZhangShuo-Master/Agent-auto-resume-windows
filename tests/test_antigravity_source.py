"""Unit tests for antigravity.LocalSource SQLite, protobuf, transcript, and turn semantics."""
from __future__ import annotations

import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest

_HERE = str(Path(__file__).resolve().parent)
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from antigravitysim import BASE, RESET, AntigravityHome, quota_error_info  # noqa: E402
from codex_auto_resume.antigravity import HistoryNotYet, LocalSource, protobuf_lite as pb  # noqa: E402
from codex_auto_resume.codex import detect  # noqa: E402
from codex_auto_resume.domain import ids  # noqa: E402

T1 = "11111111-1111-7111-8111-111111111111"
T2 = "22222222-2222-7222-8222-222222222222"
T3 = "33333333-3333-7333-8333-333333333333"
E1 = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
E2 = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb"
MARKER = ids.MARKER_PREFIX + "deadbeef12345678]"
MARKER2 = ids.MARKER_PREFIX + "cafebabe87654321]"


class AntigravitySourceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / "antigravity"
        self.ag = AntigravityHome(self.root)
        self.source = LocalSource(self.root)

    def test_fresh_empty_home_raises_history_not_yet(self):
        empty_root = Path(self.tmp.name) / "fresh"
        empty_root.mkdir()
        with self.assertRaises(HistoryNotYet):
            LocalSource(empty_root).latest_failures(BASE - 3600)

    def test_multi_step_turn_and_error_step_in_payload_only(self):
        self.ag.add_conversation(T1, workspace_uri="file:///d%3A/Repo/MyApp", project_id="proj-1")
        self.ag.add_user_step(T1, 0, "Work on feature", created_at=BASE, execution_id=E1)
        self.ag.add_progress_step(T1, 1, step_type=pb.STEP_TYPE_RUN_COMMAND, created_at=BASE + 5, execution_id=E1)
        self.ag.add_progress_step(T1, 2, step_type=pb.STEP_TYPE_PLANNER_RESPONSE, created_at=BASE + 10, execution_id=E1, tokens=25000)
        # Antigravity often puts ErrorDetails strictly in Step.24.3 with step_type=17 status=DONE
        self.ag.add_error_step(
            T1, 3, step_type=pb.STEP_TYPE_ERROR_MESSAGE, status=pb.STEP_STATUS_DONE,
            error_code=429, rpc_error_details=tuple(quota_error_info(RESET)),
            created_at=BASE + 15, execution_id=None, in_column=False, in_payload=True,
        )
        found = self.source.latest_failures(BASE - 60, shapes=True, admissible=True)
        self.assertEqual(len(found), 1)
        row = found[0]
        parsed = detect(row)
        self.assertIsNotNone(parsed)
        self.assertEqual(parsed["category"], "usage_limit")
        self.assertEqual(parsed["ordinal"], 0)
        hint = self.source.reset_hint(T1, parsed["turn_id"])
        self.assertEqual(hint["reset_at"], RESET)
        self.assertFalse(hint["uncertain"])

    def test_quota_vs_transient_429_vs_503_vs_benign_vs_canceled_vs_subagent(self):
        self.ag.add_conversation(T1)
        self.ag.add_user_step(T1, 0, "hi", created_at=BASE, execution_id=E1)
        self.ag.add_error_step(T1, 1, error_code=429, short_error="RATE_LIMIT",
                               user_error="Too many requests right now", created_at=BASE + 10)
        self.ag.add_conversation(T2)
        self.ag.add_user_step(T2, 0, "hi", created_at=BASE, execution_id=E1)
        self.ag.add_error_step(T2, 1, step_type=pb.STEP_TYPE_GENERIC, status=pb.STEP_STATUS_ERROR,
                               error_code=503, short_error="Service Unavailable",
                               user_error="backend 503", created_at=BASE + 20)
        # Benign/canceled/subagent conversations must NOT appear in latest_failures
        benign_id = "44444444-4444-7444-8444-444444444444"
        self.ag.add_conversation(benign_id)
        self.ag.add_user_step(benign_id, 0, "hi", created_at=BASE, execution_id=E1)
        self.ag.add_error_step(benign_id, 1, is_benign=True, error_code=500, created_at=BASE + 30)

        cancel_id = "55555555-5555-7555-8555-555555555555"
        self.ag.add_conversation(cancel_id)
        self.ag.add_user_step(cancel_id, 0, "hi", created_at=BASE, execution_id=E1)
        self.ag.add_error_step(cancel_id, 1, status=pb.STEP_STATUS_CANCELED, error_code=429, created_at=BASE + 30)

        sub_id = "66666666-6666-7666-8666-666666666666"
        self.ag.add_conversation(sub_id, parent_id=T1, nesting_depth=1)
        self.ag.add_user_step(sub_id, 0, "hi", created_at=BASE, execution_id=E1)
        self.ag.add_error_step(sub_id, 1, error_code=429, short_error="QUOTA_EXHAUSTED", created_at=BASE + 30)

        found = {r["thread_id"]: detect(r)["category"] for r in self.source.latest_failures(BASE - 60)}
        self.assertEqual(found, {T1: "rate_limit_transient", T2: "server_5xx"})

    def test_insufficient_credits_balance_429_classifies_as_usage_limit(self):
        self.ag.add_conversation(T3)
        self.ag.add_user_step(T3, 0, "work", created_at=BASE, execution_id=E1)
        rpc_detail = json.dumps({
            "@type": "type.googleapis.com/google.rpc.ErrorInfo",
            "reason": "INSUFFICIENT_G1_CREDITS_BALANCE",
            "metadata": {"error_number": "2008"},
        })
        self.ag.add_error_step(
            T3, 1, error_code=429,
            short_error="RESOURCE_EXHAUSTED (code 429): Resource has been exhausted (e.g. check quota).",
            user_error="Your AI credits balance is too low to continue.",
            rpc_error_details=(rpc_detail,),
            created_at=BASE + 15,
        )
        found = self.source.latest_failures(BASE - 60)
        self.assertEqual(len(found), 1)
        parsed = detect(found[0])
        self.assertIsNotNone(parsed)
        self.assertEqual(parsed["category"], "usage_limit")

    def test_identity_hides_prompt_derived_title_and_preview(self):
        self.ag.add_conversation(
            T1, workspace_uri="file:///d%3A/Projects/AgentApp", project_id="ag-proj",
            title="SUPER SECRET PROMPT TITLE", preview="PRIVATE USER TEXT",
        )
        ident = self.source.identity(T1)
        self.assertIsNone(ident["name"])
        self.assertEqual(ident["project"], "ag-proj")
        self.assertEqual(ident["cwd_basename"], "AgentApp")
        self.assertNotIn("SECRET", repr(ident))

    def test_wal_uncheckpointed_commit_visible_and_partial_transcript_marks_stale(self):
        from antigravitysim import encode_error_details, encode_error_message_payload, encode_metadata
        self.ag.add_conversation(T1)
        self.ag.add_user_step(T1, 0, "start", created_at=BASE, execution_id=E1)
        db_path = self.root / "conversations" / f"{T1}.db"
        wal_path = self.root / "conversations" / f"{T1}.db-wal"
        writer = sqlite3.connect(db_path)
        self.addCleanup(writer.close)
        writer.execute("PRAGMA journal_mode=WAL")
        writer.execute("PRAGMA wal_autocheckpoint=0")
        writer.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        writer.commit()
        main_before = db_path.read_bytes()

        # Populate healthy pre-filter cache first; uncheckpointed WAL commit must still bust it.
        self.assertEqual(self.source.latest_failures(BASE), [])

        meta = encode_metadata(created_at=BASE + 5, started_at=BASE + 5, completed_at=BASE + 5, source=pb.SOURCE_SYSTEM)
        err = encode_error_details(user_error="uncheckpointed", short_error="UNAVAILABLE", is_benign=False, error_code=503)
        payload = encode_error_message_payload(err, step_type=pb.STEP_TYPE_ERROR_MESSAGE, step_status=pb.STEP_STATUS_DONE, meta_blob=meta)
        writer.execute(
            "INSERT OR REPLACE INTO steps VALUES (?,?,?,?,?,?,NULL,NULL,NULL,?,0)",
            (1, pb.STEP_TYPE_ERROR_MESSAGE, pb.STEP_STATUS_DONE, 0, meta, err, payload),
        )
        writer.commit()
        self.assertGreater(wal_path.stat().st_size, 0)
        self.assertEqual(db_path.read_bytes(), main_before)

        found = self.source.latest_failures(BASE)
        self.assertEqual(len(found), 1)
        self.assertEqual(detect(found[0])["category"], "server_5xx")
        latest = self.source.latest(T1)
        self.assertIsNotNone(latest)
        self.assertEqual(detect(latest)["category"], "server_5xx")

        # Partial transcript (no trailing newline or higher step index) must say fresh=False
        self.ag.write_transcript(T1, [{"step_index": 0, "type": "USER_INPUT"}], trailing_newline=False, raw_tail='{"step_index": 9')
        proj = self.source.projection(T1)
        self.assertEqual(proj, {"table": True, "fresh": False})

        # Clean matching transcript makes projection fresh=True
        self.ag.write_transcript(T1, [{"step_index": 0, "type": "USER_INPUT"}, {"step_index": 1, "type": "ERROR_MESSAGE"}], trailing_newline=True)
        self.assertEqual(self.source.projection(T1), {"table": True, "fresh": True})

    def test_marker_rows_queued_rows_turn_observation_and_rescan(self):
        cid = "c" * 32
        self.ag.add_conversation(T1)
        self.ag.add_user_step(T1, 0, "initial request", created_at=BASE, execution_id=E1)
        self.ag.add_error_step(T1, 1, error_code=429, rpc_error_details=tuple(quota_error_info(RESET)), created_at=BASE + 2)
        # Queued step at idx=2
        self.ag.add_user_step(T1, 2, f"continue {MARKER}", status=pb.STEP_STATUS_QUEUED,
                              created_at=BASE + 3, client_id=cid, queued=True)
        qrows = self.source.queued_rows(T1, MARKER)
        self.assertEqual(len(qrows), 1)
        qid = qrows[0]["id"]
        self.assertEqual(self.source.queue_row(T1, qid, MARKER), {"exists": True, "has_marker": True})
        self.assertEqual(self.source.foreign_queued(T1, MARKER), 0)
        self.assertEqual(self.source.queued_step_index(T1, qid), 2)

        # Promote step 2 to committed turn E2 with progress + marker
        self.ag.add_user_step(T1, 2, f"continue {MARKER}", status=pb.STEP_STATUS_DONE,
                              created_at=BASE + 4, execution_id=E2, client_id=cid)
        self.ag.add_progress_step(T1, 3, created_at=BASE + 5, execution_id=E2)

        mrows = self.source.marker_rows(T1, MARKER)
        self.assertEqual(len(mrows), 1)
        self.assertTrue(mrows[0]["starts_turn"])
        self.assertEqual(mrows[0]["ordinal"], 2)
        obs = self.source.turn_observation(T1, mrows[0]["turn_id"], MARKER)
        self.assertTrue(obs["found"])
        self.assertTrue(obs["progress"])
        self.assertEqual(obs["foreign_user_messages"], 0)
        self.assertEqual(obs["branded_user_messages"], 1)

        # Marker embedded inside an already-started foreign execution (same execution_id E2!) -> starts_turn=False
        self.ag.add_user_step(T1, 4, f"foreign joined {MARKER2}", status=pb.STEP_STATUS_DONE,
                              created_at=BASE + 6, execution_id=E2)
        mrows2 = self.source.marker_rows(T1, MARKER2)
        self.assertEqual(len(mrows2), 1)
        self.assertFalse(mrows2[0]["starts_turn"])

        # Rescan checks later foreign user turn vs none
        failed_turn = detect(self.source.latest(T1) or {"thread_id": T1, "turn_id": pb.STEP_STATUS_DONE})  # sanity
        self.assertIsNone(failed_turn)
        turns, *_ = self.source._load_steps_and_turns(T1)
        self.assertEqual(self.source.rescan_evidence(T1, turns[0]["turn_id"]), "nothing_later")
        self.ag.add_user_step(T1, 5, "human typed next message", status=pb.STEP_STATUS_DONE, created_at=BASE + 8)
        self.assertEqual(self.source.rescan_evidence(T1, turns[0]["turn_id"]), "later_message")


if __name__ == "__main__":
    unittest.main()
