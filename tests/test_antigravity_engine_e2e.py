"""End-to-end Engine state-matrix and delivery safety tests with Antigravity adapters."""
from __future__ import annotations

from pathlib import Path
import sys
import tempfile
import unittest

_HERE = str(Path(__file__).resolve().parent)
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from antigravitysim import BASE, RESET, AntigravityHome, FakeLanguageServer, quota_error_info  # noqa: E402
from codex_auto_resume.antigravity import AntigravityBackend, LocalSource, history as ag_history, protobuf_lite as pb  # noqa: E402
from codex_auto_resume.domain import ids  # noqa: E402
from codex_auto_resume.engine import Engine  # noqa: E402
from codex_auto_resume.store import Store  # noqa: E402

T1 = "11111111-1111-7111-8111-111111111111"
E1 = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
E2 = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb"


class AntigravityEngineE2ETests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.state_dir = Path(self.tmp.name) / "state"
        self.state_dir.mkdir()
        self.ag_dir = Path(self.tmp.name) / "antigravity"
        self.bin_dir = Path(self.tmp.name) / "bin"
        self.bin_dir.mkdir()
        self.exe_path = str(self.bin_dir / "language_server.exe").lower()
        self.store = Store(self.state_dir, migrate=True, check=True)
        self.addCleanup(self.store.close)
        self.store.set_enabled(True, BASE - 10)
        self.now = [BASE + 10]
        self.ag = AntigravityHome(self.ag_dir)
        self.ag.add_conversation(T1, project_id="ag-demo")
        self.ag.add_user_step(T1, 0, "work", created_at=BASE, execution_id=E1)
        self.ag.add_error_step(T1, 1, error_code=429, rpc_error_details=tuple(quota_error_info(RESET)), created_at=BASE + 2)
        self.source = LocalSource(self.ag_dir)

    def _backend(self, pid: int = 4242) -> AntigravityBackend:
        return AntigravityBackend(
            self.ag_dir,
            source=self.source,
            proc_id=lambda p: {"pid": p, "created": 777, "path": self.exe_path},
            tcp_owner=lambda port: pid,
            extra_prefixes=(str(self.bin_dir),),
        )

    def _engine(self, backend: AntigravityBackend) -> Engine:
        return Engine(
            self.store, self.source, backend, plug=None,
            clock=lambda: self.now[0], home_lock=lambda: True,
        )

    def test_idle_paired_server_dispatches_correlates_and_recovers(self):
        with FakeLanguageServer(csrf_token="tok") as srv:
            self.ag.write_hub(srv.port, 4242, csrf_token="tok")
            srv.trajectories[T1] = {"status": "CASCADE_RUN_STATUS_IDLE"}

            def on_send(payload, _handler):
                prompt = payload["items"][0]["text"]
                self.ag.add_user_step(T1, 2, prompt, status=pb.STEP_STATUS_QUEUED, created_at=self.now[0], queued=True)
                return 200, {"cascadeId": T1, "executionStatus": "EXECUTION_STATUS_RUNNING"}

            srv.send_handler = on_send
            eng = self._engine(self._backend(4242))
            eng.tick()
            rows = self.store.all_records()
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["state"], "waiting_reset")

            # Advance past reset + grace
            self.now[0] = RESET + 100
            eng.tick()
            row = self.store.get(rows[0]["interruption_id"])
            self.assertEqual(row["state"], "queued")
            send_calls = [c for c in srv.calls if c[0].endswith("/SendUserCascadeMessage")]
            self.assertEqual(len(send_calls), 1)
            self.assertEqual(send_calls[0][1]["deliveryStrategy"], "MESSAGE_DELIVERY_STRATEGY_UNSPECIFIED")

            # Antigravity starts our turn (in progress -> turn_started) then finishes with progress (-> turn_completed -> recovered)
            prompt = send_calls[0][1]["items"][0]["text"]
            self.ag.add_user_step(T1, 2, prompt, status=pb.STEP_STATUS_DONE, created_at=self.now[0] + 1, execution_id=E2)
            self.ag.add_progress_step(T1, 3, status=pb.STEP_STATUS_RUNNING, created_at=self.now[0] + 2, execution_id=E2)
            srv.trajectories[T1] = {"status": "CASCADE_RUN_STATUS_IDLE"}

            self.now[0] += 3
            eng.tick()
            self.assertEqual(self.store.get(row["interruption_id"])["state"], "turn_started")
            self.ag.add_progress_step(T1, 3, status=pb.STEP_STATUS_DONE, created_at=self.now[0] + 2, execution_id=E2)
            self.now[0] += 5
            eng.tick()
            self.assertEqual(self.store.get(row["interruption_id"])["state"], "turn_completed")
            self.now[0] += 60
            eng.tick()
            self.assertEqual(self.store.get(row["interruption_id"])["state"], "recovered")

    def test_busy_or_closed_app_blocks_dispatch_cleanly(self):
        # Closed daemon -> waiting_for_app, never fakes app_identity
        eng_closed = self._engine(self._backend(4242))
        eng_closed.tick()
        self.now[0] = RESET + 100
        eng_closed.tick()
        rows = self.store.all_records()
        self.assertEqual(rows[0]["state"], "waiting_for_app")
        self.assertIsNone(eng_closed.backend.app_identity())

        # Live server reporting BUSY -> waiting_for_loaded_thread, never sends
        with FakeLanguageServer(csrf_token="tok") as srv:
            self.ag.write_hub(srv.port, 4242, csrf_token="tok")
            srv.trajectories[T1] = {"status": "CASCADE_RUN_STATUS_BUSY"}
            eng_busy = self._engine(self._backend(4242))
            self.now[0] += 120
            eng_busy.tick()
            self.assertEqual(self.store.get(rows[0]["interruption_id"])["state"], "waiting_for_loaded_thread")
            send_calls = [c for c in srv.calls if c[0].endswith("/SendUserCascadeMessage")]
            self.assertEqual(send_calls, [])

    def test_cancel_withdraws_queued_step_via_delete_rpc(self):
        with FakeLanguageServer(csrf_token="tok") as srv:
            self.ag.write_hub(srv.port, 4242, csrf_token="tok")
            srv.trajectories[T1] = {"status": "CASCADE_RUN_STATUS_IDLE"}

            def on_send(payload, _handler):
                self.ag.add_user_step(T1, 2, payload["items"][0]["text"], status=pb.STEP_STATUS_QUEUED,
                                      created_at=self.now[0], queued=True)
                return 200, {"cascadeId": T1}

            def on_delete(payload):
                self.ag.remove_step(T1, payload["stepIndex"])
                return 200, {"success": True}

            srv.send_handler = on_send
            srv.delete_handler = on_delete
            eng = self._engine(self._backend(4242))
            eng.tick()
            self.now[0] = RESET + 100
            eng.tick()
            row = self.store.all_records()[0]
            self.assertEqual(row["state"], "queued")

            self.store.cancel_interruption(row["interruption_id"], self.now[0] + 1)
            self.now[0] += 2
            eng.watch()
            del_calls = [c for c in srv.calls if c[0].endswith("/DeleteQueuedUserInputStep")]
            self.assertEqual(len(del_calls), 1)
            self.assertEqual(del_calls[0][1]["stepIndex"], 2)
            self.assertEqual(self.store.get(row["interruption_id"])["state"], "withdrawn_unconfirmed")

    def test_post_write_error_marks_submission_unknown_and_never_resends(self):
        with FakeLanguageServer(csrf_token="tok") as srv:
            self.ag.write_hub(srv.port, 4242, csrf_token="tok")
            srv.trajectories[T1] = {"status": "CASCADE_RUN_STATUS_IDLE"}
            srv.send_handler = lambda _p, _h: (500, {"error": "internal"})
            eng = self._engine(self._backend(4242))
            eng.tick()
            self.now[0] = RESET + 100
            eng.tick()
            row = self.store.all_records()[0]
            self.assertEqual(row["state"], "submission_unknown")
            send_calls_before = len([c for c in srv.calls if c[0].endswith("/SendUserCascadeMessage")])
            self.now[0] += 120
            eng.tick()
            send_calls_after = len([c for c in srv.calls if c[0].endswith("/SendUserCascadeMessage")])
            self.assertEqual(send_calls_before, send_calls_after)

    def test_concurrent_trajectory_busy_at_send_boundary_aborts_cleanly(self):
        with FakeLanguageServer(csrf_token="tok") as srv:
            self.ag.write_hub(srv.port, 4242, csrf_token="tok")
            call_count = [0]
            srv.trajectories[T1] = {"status": "CASCADE_RUN_STATUS_IDLE"}

            orig_backend = self._backend(4242)
            orig_trajectories_fn = orig_backend._trajectories

            def flipping_trajectories(paired):
                call_count[0] += 1
                if call_count[0] >= 3:
                    return {T1: {"status": "CASCADE_RUN_STATUS_BUSY"}}
                return orig_trajectories_fn(paired)

            orig_backend._trajectories = flipping_trajectories
            eng = self._engine(orig_backend)
            eng.tick()
            self.now[0] = RESET + 100
            eng.tick()
            row = self.store.all_records()[0]
            self.assertEqual(row["state"], "waiting_retry")
            send_calls = [c for c in srv.calls if c[0].endswith("/SendUserCascadeMessage")]
            self.assertEqual(send_calls, [])

    def test_per_pool_quota_scoping_unblocks_other_pool_thread(self):
        t2 = "22222222-2222-7222-8222-222222222222"
        # Reset T1 to Gemini model and add T2 with Claude model
        self.ag.add_error_step(
            T1, 1, error_code=429,
            rpc_error_details=tuple(quota_error_info(RESET, model="gemini-2.5-pro")),
            created_at=BASE + 2,
        )
        self.ag.add_conversation(t2, project_id="ag-claude")
        self.ag.add_user_step(t2, 0, "work 2", created_at=BASE, execution_id=E1)
        self.ag.add_error_step(
            t2, 1, error_code=429,
            rpc_error_details=tuple(quota_error_info(RESET, model="claude-sonnet-4")),
            created_at=BASE + 2,
        )

        with FakeLanguageServer(csrf_token="tok") as srv:
            self.ag.write_hub(srv.port, 4242, csrf_token="tok")
            srv.trajectories[T1] = {"status": "CASCADE_RUN_STATUS_IDLE"}
            srv.trajectories[t2] = {"status": "CASCADE_RUN_STATUS_IDLE"}
            srv.quota_payload = {
                "cascadeModelConfigData": {
                    "clientModelConfigs": [
                        {
                            "label": "Gemini 2.5 Pro",
                            "modelOrAlias": {"model": "gemini-2.5-pro"},
                            "quotaInfo": {"remainingFraction": 0.0, "resetTime": "2026-12-10T00:00:00Z"},
                        },
                        {
                            "label": "Claude Sonnet 4",
                            "modelOrAlias": {"model": "claude-sonnet-4"},
                            "quotaInfo": {"remainingFraction": 0.9, "resetTime": "2026-12-03T18:00:00Z"},
                        },
                    ]
                }
            }
            eng = self._engine(self._backend(4242))
            eng.tick()
            self.now[0] = RESET + 100
            eng.tick()
            by_thread = {r["thread_id"]: r for r in self.store.all_records()}
            self.assertEqual(by_thread[t2]["state"], "queued")
            self.assertEqual(by_thread[T1]["state"], "waiting_for_usage")
            send_threads = [c[1]["cascadeId"] for c in srv.calls if c[0].endswith("/SendUserCascadeMessage")]
            self.assertEqual(send_threads, [t2])

    def test_post_idle_verification_race_and_foreign_receipt_isolation(self):
        with FakeLanguageServer(csrf_token="tok") as srv:
            self.ag.write_hub(srv.port, 4242, csrf_token="tok")
            srv.trajectories[T1] = {"status": "CASCADE_RUN_STATUS_IDLE"}
            backend = self._backend(4242)

            # 1) Presence lock acquired by foreign process right after _trajectories()
            orig_traj = backend._trajectories

            def lock_on_third_traj(paired):
                res = orig_traj(paired)
                if len([c for c in srv.calls if c[0].endswith("/GetAllCascadeTrajectories")]) >= 1:
                    self.ag.write_presence_lock(T1, 9999, created=777)
                return res

            backend._trajectories = lock_on_third_traj
            out = backend.send(T1, f"continue {ids.short_marker('a' * 64)}")
            self.assertEqual(out, {"outcome": "not_started", "error_code": "session_held_elsewhere"})
            self.assertEqual([c for c in srv.calls if c[0].endswith("/SendUserCascadeMessage")], [])

            # Remove foreign lock and test TCP owner flip after _trajectories()
            (self.ag_dir / "presence" / f"{T1}.lock").unlink()
            backend._trajectories = orig_traj
            tcp_calls = [0]

            def flip_tcp(_port):
                tcp_calls[0] += 1
                # pair_home calls tcp_owner twice + initial _verify_target once = 3, then trajectories, then 4th fails
                return 4242 if tcp_calls[0] <= 3 else 5555

            backend._tcp_owner = flip_tcp
            out2 = backend.send(T1, f"continue {ids.short_marker('a' * 64)}")
            self.assertEqual(out2, {"outcome": "not_started", "error_code": "port_owner_changed"})
            self.assertEqual([c for c in srv.calls if c[0].endswith("/SendUserCascadeMessage")], [])

        # 2) Concurrent foreign queued row present at ACK must NEVER become our queue_id
        with FakeLanguageServer(csrf_token="tok") as srv2:
            self.ag.write_hub(srv2.port, 4242, csrf_token="tok")
            srv2.trajectories[T1] = {"status": "CASCADE_RUN_STATUS_IDLE"}

            def on_send_with_foreign_queue(_payload, _handler):
                self.ag.add_user_step(T1, 2, "human typed concurrent input", status=pb.STEP_STATUS_QUEUED,
                                      created_at=self.now[0], queued=True)
                return 200, {"cascadeId": T1, "executionStatus": "EXECUTION_STATUS_RUNNING"}

            srv2.send_handler = on_send_with_foreign_queue
            eng = self._engine(self._backend(4242))
            eng.tick()
            self.now[0] = RESET + 100
            eng.tick()
            row = self.store.all_records()[0]
            self.assertEqual(row["state"], "queued")
            self.assertIsNone(row["queue_id"])
            # Watching with only the foreign queued row does NOT wrongly hand over as queued_item_edited
            self.now[0] += 2
            eng.watch()
            self.assertNotEqual(self.store.get(row["interruption_id"])["state"], "handed_over")

    def test_delete_queue_requires_marker_ownership_and_checks_removal_on_empty_ack(self):
        with FakeLanguageServer(csrf_token="tok") as srv:
            self.ag.write_hub(srv.port, 4242, csrf_token="tok")
            backend = self._backend(4242)
            # Foreign queued step without our marker -> queue_id rejected for deletion
            self.ag.add_user_step(T1, 2, "edited user text without marker", status=pb.STEP_STATUS_QUEUED,
                                  created_at=BASE + 5, queued=True)
            qid = ag_history.queue_uuid(T1, 2)
            self.assertFalse(backend.delete_queue(T1, qid))
            self.assertEqual([c for c in srv.calls if c[0].endswith("/DeleteQueuedUserInputStep")], [])

            # Replace with our marker -> foreign presence lock refuses deletion
            marker = ids.short_marker("a" * 64)
            self.ag.add_user_step(T1, 2, f"continue {marker}", status=pb.STEP_STATUS_QUEUED,
                                  created_at=BASE + 6, queued=True)
            self.ag.write_presence_lock(T1, 9999, created=777)
            self.assertFalse(backend.delete_queue(T1, qid))
            (self.ag_dir / "presence" / f"{T1}.lock").unlink()

            # Empty {} ACK without DB deletion -> False; empty {} ACK after DB deletion -> True
            srv.delete_handler = lambda _p: (200, {})
            self.assertFalse(backend.delete_queue(T1, qid))

            def remove_then_empty_ack(payload):
                self.ag.remove_step(T1, payload["stepIndex"])
                return 200, {}

            srv.delete_handler = remove_then_empty_ack
            self.assertTrue(backend.delete_queue(T1, qid))

    def test_cli_home_without_daemon_dispatches_correlates_and_recovers(self):
        from unittest import mock

        cli_dir = Path(self.tmp.name) / "antigravity-cli"
        cli_ag = AntigravityHome(cli_dir, kind="cli")
        cli_ag.add_conversation(T1, project_id="ag-cli-demo")
        cli_ag.add_user_step(T1, 0, "work", created_at=BASE, execution_id=E1)
        cli_ag.add_error_step(T1, 1, error_code=429, rpc_error_details=tuple(quota_error_info(RESET)), created_at=BASE + 2)
        cli_source = LocalSource(cli_dir, kind="cli")
        fake_agy = self.bin_dir / "agy.exe"
        fake_agy.write_bytes(b"MZ")

        # Paired server absent, CLI ready -> app_identity reports mode="cli"
        spawned_calls = []

        class FakeProc:
            def __init__(self, code=0):
                self._code = code

            def poll(self):
                return self._code

        def fake_cli_runner(exe_path, thread_id, prompt):
            from codex_auto_resume.antigravity import cli_delivery

            argv = cli_delivery.build_cli_argv(exe_path, thread_id, prompt)
            spawned_calls.append((exe_path, thread_id, prompt, argv))
            # Simulated agy --print execution starts our turn in SQLite immediately after spawn
            cli_ag.add_user_step(T1, 2, prompt, status=pb.STEP_STATUS_DONE, created_at=self.now[0] + 1, execution_id=E2)
            cli_ag.add_progress_step(T1, 3, status=pb.STEP_STATUS_RUNNING, created_at=self.now[0] + 2, execution_id=E2)
            return FakeProc(code=None)

        backend = AntigravityBackend(
            cli_dir,
            source=cli_source,
            agy_exe=fake_agy,
            cli_runner=fake_cli_runner,
            extra_prefixes=(str(self.bin_dir),),
        )
        # Stub usage runner so quota check passes after reset
        backend._usage_runner = lambda *_a, **_kw: {
            "groups": [{"label": "Gemini", "buckets": [{"id": "gemini-5h", "window": "5h", "remainingFraction": 1.0}]}]
        }

        ident = backend.app_identity()
        self.assertIsNotNone(ident)
        self.assertEqual(ident["mode"], "cli")
        self.assertEqual(ident["kind"], "cli")

        # Verify Popen helper builds exact non-interactive windowless flags (no --last / --continue)
        with mock.patch("codex_auto_resume.antigravity.cli_delivery.subprocess.Popen") as popen_mock:
            from codex_auto_resume.antigravity import cli_delivery

            cli_delivery.launch_cli_resume(fake_agy, T1, "continue work")
            popen_argv = popen_mock.call_args.args[0]
            self.assertEqual(popen_argv[0], str(fake_agy))
            self.assertEqual(popen_argv[1], f"--resume={T1}")
            self.assertIn("--disable-slash-commands", popen_argv)
            self.assertIn("--output-format=json", popen_argv)
            self.assertEqual(popen_argv[-1], "--print=continue work")
            self.assertFalse(any(tok in ("--last", "-c", "--continue") for tok in popen_argv))

        eng = Engine(self.store, cli_source, backend, plug=None, clock=lambda: self.now[0], home_lock=lambda: True)
        eng.tick()
        rows = self.store.all_records()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["state"], "waiting_reset")

        self.now[0] = RESET + 100
        eng.tick()
        self.assertEqual(len(spawned_calls), 1)
        self.assertEqual(spawned_calls[0][1], T1)
        self.assertIn(ids.MARKER_PREFIX, spawned_calls[0][2])

        # Dispatched record enters queued immediately, then correlates to turn_started -> turn_completed -> recovered
        row = self.store.get(rows[0]["interruption_id"])
        self.assertEqual(row["state"], "queued")
        self.now[0] += 3
        eng.tick()
        self.assertEqual(self.store.get(row["interruption_id"])["state"], "turn_started")
        cli_ag.add_progress_step(T1, 3, status=pb.STEP_STATUS_DONE, created_at=self.now[0] + 4, execution_id=E2)
        self.now[0] += 10
        eng.tick()
        self.assertEqual(self.store.get(row["interruption_id"])["state"], "turn_completed")
        self.now[0] += 60
        eng.tick()
        self.assertEqual(self.store.get(row["interruption_id"])["state"], "recovered")

    def test_cli_home_safety_guards_block_busy_locked_inflight_and_consent_refusal(self):
        from contextlib import contextmanager

        cli_dir = Path(self.tmp.name) / "antigravity-cli"
        cli_ag = AntigravityHome(cli_dir, kind="cli")
        cli_ag.add_conversation(T1, project_id="ag-cli-safe")
        cli_ag.add_user_step(T1, 0, "work", status=pb.STEP_STATUS_DONE, created_at=BASE, execution_id=E1)
        cli_source = LocalSource(cli_dir, kind="cli")
        fake_agy = self.bin_dir / "agy.exe"
        fake_agy.write_bytes(b"MZ")

        # Desktop home NEVER falls back to CLI even if agy.exe exists
        desktop_backend = AntigravityBackend(
            self.ag_dir,
            source=self.source,
            agy_exe=fake_agy,
            extra_prefixes=(str(self.bin_dir),),
        )
        self.assertIsNone(desktop_backend.app_identity())

        # Paired server on CLI home still takes precedence over CLI mode
        with FakeLanguageServer(csrf_token="tok") as srv:
            hub_path = cli_ag.write_hub(srv.port, 4242, csrf_token="tok")
            paired_cli = AntigravityBackend(
                cli_dir,
                source=cli_source,
                agy_exe=fake_agy,
                proc_id=lambda p: {"pid": p, "created": 777, "path": self.exe_path},
                tcp_owner=lambda _port: 4242,
                extra_prefixes=(str(self.bin_dir),),
            )
            paired_ident = paired_cli.app_identity()
            self.assertIsNotNone(paired_ident)
            self.assertNotIn("mode", paired_ident)

        # CLI fallback checks
        hub_path.unlink()
        calls = []

        class LiveProc:
            def __init__(self, alive=True):
                self.alive = alive

            def poll(self):
                return None if self.alive else 0

        proc_obj = LiveProc(alive=True)

        def ok_runner(exe, tid, prompt):
            calls.append((exe, tid, prompt))
            return proc_obj

        backend = AntigravityBackend(
            cli_dir,
            source=cli_source,
            agy_exe=fake_agy,
            proc_id=lambda p: {"pid": p, "created": 777, "path": self.exe_path},
            cli_runner=ok_runner,
            extra_prefixes=(str(self.bin_dir),),
        )
        cli_ident = backend.app_identity()
        self.assertEqual(cli_ident["mode"], "cli")
        self.assertEqual(backend.loaded(T1, cli_ident), "loaded")

        # In-progress turn -> loaded returns "elsewhere" and send refuses
        cli_ag.add_progress_step(T1, 1, status=pb.STEP_STATUS_RUNNING, created_at=BASE + 2, execution_id=E1)
        self.assertEqual(backend.loaded(T1, cli_ident), "elsewhere")
        self.assertEqual(backend.send(T1, "go")["error_code"], "trajectory_not_idle")

        # Return to idle, add foreign presence lock -> "elsewhere" & refused
        cli_ag.add_progress_step(T1, 1, status=pb.STEP_STATUS_DONE, created_at=BASE + 3, execution_id=E1)
        cli_ag.write_presence_lock(T1, 9999, created=777)
        self.assertEqual(backend.loaded(T1, cli_ident), "elsewhere")
        self.assertEqual(backend.send(T1, "go")["error_code"], "session_held_elsewhere")
        (cli_dir / "presence" / f"{T1}.lock").unlink()

        # Missing DB -> "notLoaded" & refused
        missing_id = "33333333-3333-7333-8333-333333333333"
        self.assertEqual(backend.loaded(missing_id, cli_ident), "notLoaded")
        self.assertEqual(backend.send(missing_id, "go")["error_code"], "conversation_not_found")

        # launch_guard refusal -> not_started, never spawns
        @contextmanager
        def refuse():
            yield False

        self.assertEqual(backend.send(T1, "go", launch_guard=refuse())["error_code"], "queue_consent_refused")
        self.assertEqual(calls, [])

        # OSError from runner -> cli_launch_failed (not_started)
        backend._cli_runner = mock_err = lambda *_a: (_ for _ in ()).throw(OSError("spawn failed"))
        self.assertIsNotNone(mock_err)
        self.assertEqual(backend.send(T1, "go")["error_code"], "cli_launch_failed")

        # Successful non-blocking launch marks active child -> second send blocked until process exits
        backend._cli_runner = ok_runner
        out = backend.send(T1, f"go {ids.short_marker('a' * 64)}")
        self.assertEqual(out, {"outcome": "accepted", "queue_id": None})
        self.assertEqual(backend.loaded(T1, cli_ident), "elsewhere")
        self.assertEqual(backend.send(T1, "again")["error_code"], "cli_turn_in_flight")
        proc_obj.alive = False
        self.assertEqual(backend.loaded(T1, cli_ident), "loaded")


if __name__ == "__main__":
    unittest.main()
