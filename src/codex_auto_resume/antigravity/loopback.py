"""Loopback-only Connect RPC HTTP+JSON client for local Antigravity LanguageServer.

Strictly binds to literal ``127.0.0.1``, restricts RPC paths to a closed set of
five methods, disables redirects, caps reads, and separates pre-connect refusals
from ambiguous post-write errors.
"""
from __future__ import annotations

import http.client
import json
import ssl

LOOPBACK_HOST = "127.0.0.1"
MAX_RESPONSE_BYTES = 2 * 1024 * 1024

RPC_GET_STATUS = "/exa.language_server_pb.LanguageServerService/GetStatus"
RPC_RETRIEVE_QUOTA = "/exa.language_server_pb.LanguageServerService/RetrieveUserQuotaSummary"
RPC_GET_TRAJECTORIES = "/exa.language_server_pb.LanguageServerService/GetAllCascadeTrajectories"
RPC_SEND_USER_MESSAGE = "/exa.language_server_pb.LanguageServerService/SendUserCascadeMessage"
RPC_DELETE_QUEUED_STEP = "/exa.language_server_pb.LanguageServerService/DeleteQueuedUserInputStep"

ALLOWED_RPCS = frozenset({
    RPC_GET_STATUS,
    RPC_RETRIEVE_QUOTA,
    RPC_GET_TRAJECTORIES,
    RPC_SEND_USER_MESSAGE,
    RPC_DELETE_QUEUED_STEP,
})


class LoopbackError(RuntimeError):
    """Raised when a loopback Connect RPC request fails before or after transmission."""

    def __init__(self, code: str, *, before_send: bool = False, status: int | None = None):
        super().__init__(code)
        self.code = code
        self.before_send = before_send
        self.status = status


def _localhost_tls_context() -> ssl.SSLContext:
    """Create a client TLS context scoped to PID-verified 127.0.0.1 loopback hubs."""
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    return ctx


def connect_rpc(port: int, *, scheme: str = "http", timeout: float = 3.0) -> http.client.HTTPConnection:
    """Open a loopback HTTP or HTTPS connection to ``127.0.0.1:port`` before transmitting."""
    if type(port) is not int or not 1 <= port <= 65535:
        raise LoopbackError("invalid_port", before_send=True)
    if scheme == "https":
        conn = http.client.HTTPSConnection(LOOPBACK_HOST, port, timeout=timeout, context=_localhost_tls_context())
    elif scheme == "http":
        conn = http.client.HTTPConnection(LOOPBACK_HOST, port, timeout=timeout)
    else:
        raise LoopbackError("invalid_scheme", before_send=True)
    try:
        conn.connect()
    except OSError:
        try:
            conn.close()
        except Exception:
            pass
        raise LoopbackError("connect_refused", before_send=True) from None
    return conn


def write_rpc(conn: http.client.HTTPConnection, csrf_token: str, rpc_path: str,
              payload: dict | None = None) -> None:
    """Write one allowlisted Connect RPC POST onto an already-connected loopback socket."""
    if not isinstance(csrf_token, str) or not csrf_token:
        raise LoopbackError("missing_csrf_token", before_send=True)
    if rpc_path not in ALLOWED_RPCS:
        raise LoopbackError("disallowed_rpc", before_send=True)
    if payload is None:
        payload = {}
    if not isinstance(payload, dict):
        raise LoopbackError("invalid_payload", before_send=True)

    body = json.dumps(payload, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8")
    headers = {
        "Content-Type": "application/json",
        "Connect-Protocol-Version": "1",
        "x-codeium-csrf-token": csrf_token,
        "x-antigravity-csrf-token": csrf_token,
    }
    try:
        conn.request("POST", rpc_path, body=body, headers=headers)
    except OSError:
        try:
            conn.close()
        except Exception:
            pass
        raise LoopbackError("write_failed", before_send=False) from None


def begin_rpc(port: int, csrf_token: str, rpc_path: str, payload: dict | None = None,
              *, scheme: str = "http", timeout: float = 3.0) -> http.client.HTTPConnection:
    """Connect to loopback server and transmit one allowlisted Connect RPC POST."""
    conn = connect_rpc(port, scheme=scheme, timeout=timeout)
    try:
        write_rpc(conn, csrf_token, rpc_path, payload)
        return conn
    except Exception:
        try:
            conn.close()
        except Exception:
            pass
        raise


def finish_rpc(conn: http.client.HTTPConnection) -> dict:
    """Read and validate JSON response from an already-transmitted loopback RPC connection."""
    try:
        try:
            resp = conn.getresponse()
        except Exception:
            raise LoopbackError("response_timeout_or_error", before_send=False) from None
        if 300 <= resp.status < 400:
            raise LoopbackError("redirect_refused", before_send=False, status=resp.status)
        raw = resp.read(MAX_RESPONSE_BYTES + 1)
        if len(raw) > MAX_RESPONSE_BYTES:
            raise LoopbackError("response_too_large", before_send=False, status=resp.status)
        if resp.status != 200:
            raise LoopbackError("http_error", before_send=False, status=resp.status)
        if not raw:
            return {}
        try:
            parsed = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            raise LoopbackError("invalid_json", before_send=False, status=resp.status) from None
        if not isinstance(parsed, dict):
            raise LoopbackError("unexpected_json_shape", before_send=False, status=resp.status)
        return parsed
    finally:
        try:
            conn.close()
        except Exception:
            pass


def request_rpc(port: int, csrf_token: str, rpc_path: str, payload: dict | None = None,
                *, scheme: str = "http", timeout: float = 3.0) -> dict:
    """Call one allowlisted Connect RPC endpoint over HTTP/HTTPS+JSON on ``127.0.0.1``."""
    conn = begin_rpc(port, csrf_token, rpc_path, payload, scheme=scheme, timeout=timeout)
    return finish_rpc(conn)
