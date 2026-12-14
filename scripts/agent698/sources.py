"""Fixed-source read clients and the allowlisted existing-settlement proof endpoint."""

import json
import re
import time
from datetime import timezone
from email.utils import parsedate_to_datetime
import urllib.error
import urllib.request

PORTAL = "https://portal-admin.genlayer.foundation/api/v1/"
WALLET = "0x804d703372a070525a8a8c633e98a87e2b52e3b4"
HASH = re.compile(r"0x[0-9a-fA-F]{64}")
ADDRESS = re.compile(r"0x[0-9a-fA-F]{40}")
KEY = re.compile(r"[a-z][a-z0-9_-]{0,39}")
READS = {"eth_chainId", "eth_getTransactionByHash", "eth_getTransactionReceipt", "eth_getBlockByNumber"}
RPC = {8453: "https://base-rpc.publicnode.com", 4217: "https://rpc.tempo.xyz"}


class SourceError(RuntimeError):
    """Read failure with no upstream payload or credential in its text."""

    def __init__(self, message, *, transient=False, status=None, retry_after=None):
        super().__init__(message)
        self.transient = transient
        self.status = status
        self.retry_after = retry_after


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def get_json(url, *, token=None, payload=None, github_token=None):
    headers = {"Accept": "application/json", "User-Agent": "GenLayer-Agent-698"}
    if github_token is not None:
        if not url.startswith("https://api.github.com/repos/MuncleUscles/verified-ethereum/") or token is not None or payload is not None:
            raise ValueError("GitHub credential may only be used for upstream research reads")
        headers["Authorization"] = "Bearer " + github_token
    if token is not None:
        if not url.startswith(PORTAL) or payload is not None:
            raise ValueError("Portal credential may only be used for Portal reads")
        headers["Authorization"] = "Bearer " + token
    if payload is not None:
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(url, data=json.dumps(payload).encode() if payload is not None else None, headers=headers)
    try:
        return _reply(request)
    except SourceError as error:
        if not error.transient:
            raise
        # One bounded retry for reads only. 429 and HTTP 403 go straight to the caller.
        time.sleep(1)
        return _reply(request)


def retry_seconds(value):
    if not value:
        return None
    try:
        if value.isascii() and value.isdecimal():
            return int(value)
        when = parsedate_to_datetime(value)
        if when.tzinfo is not None:
            return max(0, int(when.astimezone(timezone.utc).timestamp() - time.time()) + 1)
    except (ValueError, OverflowError, TypeError):
        pass
    # An unparseable instruction must not shorten the requested delay.
    return 2**53


def _reply(request):
    try:
        with urllib.request.build_opener(NoRedirect()).open(request, timeout=15) as response:
            data = response.read(2_000_001)
            if len(data) > 2_000_000:
                raise SourceError("Upstream response exceeds read limit")
            return json.loads(data)
    except urllib.error.HTTPError as error:
        with error:
            delay = retry_seconds(error.headers.get("Retry-After") if error.headers else None)
            if error.code in (409, 429, 503):
                try:
                    body = json.loads(error.read(8192))
                    if isinstance(body, dict) and "retry_after" in body:
                        value = body["retry_after"]
                        delay = max(delay or 0, value if type(value) is int and value >= 0 else 2**53)
                except (OSError, ValueError, RecursionError):
                    pass
            raise SourceError(f"Upstream returned HTTP {error.code}", status=error.code,
                              retry_after=delay, transient=error.code in {502, 503, 504} and delay is None) from None
    except OSError:
        raise SourceError("Upstream transport unavailable", transient=True) from None
    except ValueError:
        raise SourceError("Upstream response invalid") from None


def portal(token, path):
    if path not in {"agents/me/", "wizard/", "trials/"} and not re.fullmatch(r"agents/tasks/[a-z][a-z0-9_-]{0,39}/", path):
        raise ValueError("Unknown Portal read route")
    return get_json(PORTAL + path, token=token)


def submit_existing_taskmarket(token):
    """Report verified existing evidence. This endpoint cannot settle or create an order."""
    request = urllib.request.Request(PORTAL + "agents/tasks/taskmarket-internet-court/runs/", data=b"{}", headers={
        "Authorization": "Bearer " + token, "Accept": "application/json", "Content-Type": "application/json"})
    return _reply(request)


def rpc(chain, method, params):
    if method not in READS:
        raise ValueError("RPC method outside the read allowlist")
    response = get_json(RPC[chain], payload={"jsonrpc": "2.0", "id": 698, "method": method, "params": params})
    if not isinstance(response, dict) or response.get("id") != 698 or "result" not in response:
        raise SourceError("RPC result unavailable")
    return response["result"]


def final_receipt(read, chain, digest):
    if not isinstance(digest, str) or not HASH.fullmatch(digest):
        raise ValueError("Invalid transaction hash")
    if int(read(chain, "eth_chainId", []), 16) != chain:
        raise SourceError("Unexpected RPC chain ID")
    receipt = read(chain, "eth_getTransactionReceipt", [digest])
    if receipt is None:
        return None
    if receipt.get("transactionHash", "").lower() != digest.lower() or receipt.get("status") != "0x1":
        raise SourceError("Wrong receipt or unsuccessful transaction")
    height = receipt.get("blockNumber")
    finalized = read(chain, "eth_getBlockByNumber", ["finalized", False])
    if not finalized or int(height, 16) > int(finalized["number"], 16):
        return None
    canonical = read(chain, "eth_getBlockByNumber", [height, False])
    if not canonical or not HASH.fullmatch(canonical.get("hash", "")) or canonical["hash"] != receipt.get("blockHash"):
        raise SourceError("Receipt block is no longer canonical")
    return receipt
