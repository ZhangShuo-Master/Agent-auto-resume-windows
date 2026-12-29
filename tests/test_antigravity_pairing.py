"""Unit tests for antigravity.pairing hub binding and presence lock safety."""
from __future__ import annotations

import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

_HERE = str(Path(__file__).resolve().parent)
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from antigravitysim import AntigravityHome, FakeLanguageServer  # noqa: E402
from codex_auto_resume.antigravity import loopback, pairing  # noqa: E402
from codex_auto_resume.domain.errors import AdapterError  # noqa: E402

T1 = "11111111-1111-7111-8111-111111111111"


class AntigravityPairingTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name) / "antigravity"
        self.ag = AntigravityHome(self.home)
        self.prefix = str(Path(self.tmp.name) / "bin")
        self.exe_path = str(Path(self.prefix) / "language_server.exe").lower()

    def _proc_ok(self, pid, created=1000):
        return {"pid": pid, "created": created, "path": self.exe_path}

    def test_valid_hub_pairs_only_when_pid_binary_port_and_csrf_all_match(self):
        with FakeLanguageServer(csrf_token="<good-tok>") as srv:
            self.ag.write_hub(srv.port, os.getpid(), csrf_token="<good-tok>")
            paired = pairing.pair_home(
                self.home,
                proc_id=lambda pid: self._proc_ok(pid, 555),
                tcp_owner=lambda port: os.getpid() if port == srv.port else None,
                extra_prefixes=(self.prefix,),
            )
            self.assertIsNotNone(paired)
            self.assertEqual(paired["pid"], os.getpid())
            self.assertEqual(paired["port"], srv.port)
            self.assertEqual(paired["created"], 555)

            # Wrong token fails RPC GetStatus -> fail closed
            self.ag.write_hub(srv.port, os.getpid(), csrf_token="<bad-tok>")
            self.assertIsNone(pairing.pair_home(
                self.home,
                proc_id=lambda pid: self._proc_ok(pid, 555),
                tcp_owner=lambda port: os.getpid() if port == srv.port else None,
                extra_prefixes=(self.prefix,),
            ))

    def test_stale_reused_pid_wrong_tcp_owner_and_multiple_hubs_fail_closed(self):
        with FakeLanguageServer(csrf_token="tok") as srv1, FakeLanguageServer(csrf_token="tok") as srv2:
            self.ag.write_hub(srv1.port, 1001, csrf_token="tok")
            # Dead process
            def dead(_pid):
                raise AdapterError("process_exited")
            self.assertIsNone(pairing.pair_home(
                self.home, proc_id=dead, tcp_owner=lambda _p: 1001, extra_prefixes=(self.prefix,)
            ))
            # Untrusted binary path (reused PID running something else)
            self.assertIsNone(pairing.pair_home(
                self.home,
                proc_id=lambda pid: {"pid": pid, "created": 10, "path": r"c:\windows\system32\notepad.exe"},
                tcp_owner=lambda _p: 1001,
                extra_prefixes=(self.prefix,),
            ))
            # Wrong TCP listener PID
            self.assertIsNone(pairing.pair_home(
                self.home,
                proc_id=lambda pid: self._proc_ok(pid, 10),
                tcp_owner=lambda _p: 9999,
                extra_prefixes=(self.prefix,),
            ))
            # Two valid hubs in one daemon folder -> ambiguous -> fail closed
            self.ag.write_hub(srv2.port, 1002, csrf_token="tok", filename="hub_2.json")
            self.assertIsNone(pairing.pair_home(
                self.home,
                proc_id=lambda pid: self._proc_ok(pid, 10),
                tcp_owner=lambda port: 1001 if port == srv1.port else 1002 if port == srv2.port else None,
                extra_prefixes=(self.prefix,),
            ))

    def test_presence_holder_states(self):
        self.assertEqual(pairing.presence_holder(self.home, T1), "none")
        # Corrupt lock -> unknown
        self.ag.write_presence_lock(T1, None, raw_text="{bad json")
        self.assertEqual(pairing.presence_holder(self.home, T1), "unknown")
        # Exited PID -> none
        self.ag.write_presence_lock(T1, 2222, created=99)
        def exited(_pid):
            raise AdapterError("process_exited")
        self.assertEqual(pairing.presence_holder(self.home, T1, proc_id=exited), "none")
        # Created mismatch (reused PID) -> none
        self.assertEqual(
            pairing.presence_holder(self.home, T1, paired_pid=2222, proc_id=lambda pid: self._proc_ok(pid, 500)),
            "none",
        )
        # Access denied -> unknown
        def denied(_pid):
            raise AdapterError("process_identity_unavailable")
        self.assertEqual(pairing.presence_holder(self.home, T1, proc_id=denied), "unknown")
        # Paired PID -> paired; foreign PID -> foreign
        self.ag.write_presence_lock(T1, 2222, created=500)
        self.assertEqual(
            pairing.presence_holder(self.home, T1, paired_pid=2222, proc_id=lambda pid: self._proc_ok(pid, 500)),
            "paired",
        )
        self.assertEqual(
            pairing.presence_holder(self.home, T1, paired_pid=3333, proc_id=lambda pid: self._proc_ok(pid, 500)),
            "foreign",
        )

    def test_presence_holder_handles_zero_byte_and_os_locked_files(self):
        lock_path = self.home / "presence" / f"{T1}.lock"
        lock_path.parent.mkdir(parents=True, exist_ok=True)
        lock_path.write_bytes(b"")

        # 0-byte idle lock with no OS handle holders -> none
        self.assertEqual(
            pairing.presence_holder(self.home, T1, paired_pid=26356, file_holders=lambda _p: []),
            "none",
        )
        # 0-byte lock held solely by the paired language_server -> paired
        self.assertEqual(
            pairing.presence_holder(
                self.home, T1, paired_pid=26356,
                file_holders=lambda _p: [{"pid": 26356, "created": 100}],
            ),
            "paired",
        )
        # 0-byte lock held by another PID or without a paired PID -> foreign
        self.assertEqual(
            pairing.presence_holder(
                self.home, T1, paired_pid=26356,
                file_holders=lambda _p: [{"pid": 99999, "created": 100}],
            ),
            "foreign",
        )
        self.assertEqual(
            pairing.presence_holder(
                self.home, T1, paired_pid=None,
                file_holders=lambda _p: [{"pid": 26356, "created": 100}],
            ),
            "foreign",
        )
        # Restart Manager unavailable -> fail closed (unknown)
        def rm_fail(_p):
            raise AdapterError("resource_inventory_failed")
        self.assertEqual(
            pairing.presence_holder(self.home, T1, paired_pid=26356, file_holders=rm_fail),
            "unknown",
        )

        # OS-locked (PermissionError on read_bytes) resolved via Restart Manager
        with mock.patch.object(Path, "read_bytes", side_effect=PermissionError("locked")):
            self.assertEqual(
                pairing.presence_holder(
                    self.home, T1, paired_pid=26356,
                    file_holders=lambda _p: [{"pid": 26356, "created": 100}],
                ),
                "paired",
            )
            self.assertEqual(
                pairing.presence_holder(
                    self.home, T1, paired_pid=26356,
                    file_holders=lambda _p: [{"pid": 77777, "created": 100}],
                ),
                "foreign",
            )
            # Unreadable lock with no identifiable OS holder -> fail closed (unknown)
            self.assertEqual(
                pairing.presence_holder(self.home, T1, paired_pid=26356, file_holders=lambda _p: []),
                "unknown",
            )

    def test_https_only_hub_error_status_and_identity_drift(self):
        seen_calls = []

        def fake_rpc(port, token, rpc_path, payload, *, scheme="http", timeout=2.0):
            seen_calls.append((port, token, rpc_path, scheme))
            return {"status": "ok"}

        # httpsPort hub pairs cleanly using scheme="https"
        (self.home / "daemon" / "hub_tls.json").write_text(
            '{"pid": 2020, "httpsPort": 18443, "csrfToken": "tls-tok"}',
            encoding="utf-8",
        )
        paired = pairing.pair_home(
            self.home,
            proc_id=lambda pid: self._proc_ok(pid, 888),
            tcp_owner=lambda port: 2020 if port == 18443 else None,
            rpc_call=fake_rpc,
            extra_prefixes=(self.prefix,),
        )
        self.assertIsNotNone(paired)
        self.assertEqual(paired["scheme"], "https")
        self.assertEqual(seen_calls[-1][3], "https")

        # Verify loopback HTTPS context configuration without touching external servers
        ctx = loopback._localhost_tls_context()
        self.assertFalse(ctx.check_hostname)
        self.assertEqual(ctx.verify_mode, loopback.ssl.CERT_NONE)

        # GetStatus error payload fails closed
        self.assertIsNone(pairing.pair_home(
            self.home,
            proc_id=lambda pid: self._proc_ok(pid, 888),
            tcp_owner=lambda port: 2020 if port == 18443 else None,
            rpc_call=lambda *a, **kw: {"error": "unauthenticated"},
            extra_prefixes=(self.prefix,),
        ))

        # PID creation-time drift during GetStatus fails closed
        snapshots = iter([self._proc_ok(2020, 888), self._proc_ok(2020, 999)])
        self.assertIsNone(pairing.pair_home(
            self.home,
            proc_id=lambda pid: next(snapshots),
            tcp_owner=lambda port: 2020 if port == 18443 else None,
            rpc_call=lambda *a, **kw: {"status": "ok"},
            extra_prefixes=(self.prefix,),
        ))

        # Verify _localhost HTTPS connection factory targets LOOPBACK_HOST
        with mock.patch.object(loopback.http.client, "HTTPSConnection") as https_cls:
            conn = loopback.connect_rpc(18443, scheme="https")
            https_cls.assert_called_once()
            self.assertEqual(https_cls.call_args.args[:2], ("127.0.0.1", 18443))
            conn.connect.assert_called_once()


if __name__ == "__main__":
    unittest.main()
