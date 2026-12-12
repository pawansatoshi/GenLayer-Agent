"""GitHub-authorized coordinator client. It records write intent before side effects."""

import argparse
import hashlib
import json
import os
import urllib.error
import urllib.parse
import urllib.request

from .sources import WALLET, NoRedirect

URL = "https://genlayer-698-gateway.vercel.app/transaction-coordination"
MAX_TRANSACTION_WEI = 10**17


class CoordinationError(RuntimeError):
    """The shared coordinator did not authorize an operation."""


def _json_request(request):
    try:
        with urllib.request.build_opener(NoRedirect()).open(request, timeout=20) as response:
            value = json.load(response)
            if isinstance(value, dict):
                return value
    except urllib.error.HTTPError as error:
        if error.code == 409:
            try:
                result = json.loads(error.read(1000))
                reason = result.get("error")
                if reason in {"busy", "duplicate", "conflict", "capacity", "nonce_conflict", "operations_disabled"}:
                    raise CoordinationError(reason) from None
            except (ValueError, AttributeError):
                pass
        raise CoordinationError("Coordinator rejected the request") from None
    except (OSError, ValueError):
        raise CoordinationError("Coordinator identity, transport or operation unavailable") from None
    raise CoordinationError("Invalid coordinator response")


def oidc_token():
    endpoint = urllib.parse.urlsplit(os.environ.get("ACTIONS_ID_TOKEN_REQUEST_URL", ""))
    credential = os.environ.get("ACTIONS_ID_TOKEN_REQUEST_TOKEN", "")
    if endpoint.scheme != "https" or not endpoint.hostname or not endpoint.hostname.endswith(".actions.githubusercontent.com") or endpoint.username or endpoint.password or endpoint.fragment or not credential:
        raise CoordinationError("GitHub Actions OIDC unavailable")
    params = urllib.parse.parse_qsl(endpoint.query)
    if any(key == "audience" for key, _ in params):
        raise CoordinationError("Unexpected preselected OIDC audience")
    url = endpoint._replace(query=urllib.parse.urlencode([*params, ("audience", URL)])).geturl()
    result = _json_request(urllib.request.Request(url, headers={"Authorization": "Bearer " + credential}))
    token = result.get("value")
    if not isinstance(token, str) or not token:
        raise CoordinationError("GitHub Actions did not provide an OIDC token")
    return token


class Coordinator:
    def __init__(self, operation=None, *, nonce=None):
        self.operation = hashlib.sha256(operation.encode()).hexdigest() if operation else None
        self.nonce = nonce

    def request(self, action, **fields):
        data = {"action": action, **fields}
        if self.operation:
            data["operation"] = self.operation
        request = urllib.request.Request(URL, data=json.dumps(data).encode(),
                                         headers={"Authorization": "Bearer " + oidc_token(),
                                                  "Content-Type": "application/json"})
        result = _json_request(request)
        if result.get("ok") is not True:
            raise CoordinationError("Coordinator did not authorize the operation")
        return result

    def begin(self):
        self.request("reserve", nonce=self.nonce)
        self.request("intent")

    def complete(self, evidence):
        self.request("complete", evidence=hashlib.sha256(evidence.encode()).hexdigest())

    def guard(self, provider, chain, *, quoted_fee):
        original = provider.make_request
        # Web3's default allowlist includes eth_sendRawTransaction. An ambiguous
        # send must return to reconciliation after exactly one network request.
        provider.exception_retry_configuration = None

        def make_request(method, params):
            if method in {"eth_sendTransaction", "sim_fundAccount"}:
                raise CoordinationError("Unsupported transaction transport")
            if method == "eth_sendRawTransaction":
                digest = verify_envelope(params[0], chain, self.nonce, quoted_fee=quoted_fee)
                # A confirmed ledger update is required before raw bytes are sent to Studio.
                self.request("broadcast", tx=digest)
            return original(method, params)

        provider.make_request = make_request
        return provider


def verify_envelope(raw, chain, nonce, *, quoted_fee):
    from eth_account import Account
    from eth_account._utils.legacy_transactions import Transaction
    from eth_account.typed_transactions import TypedTransaction
    from hexbytes import HexBytes
    from web3 import Web3

    try:
        data = HexBytes(raw)
        if data[0] in (1, 2):
            fields = TypedTransaction.from_bytes(data).as_dict()
            actual_chain = fields["chainId"]
        elif data[0] >= 0xC0:
            fields = Transaction.from_bytes(data).as_dict()
            actual_chain = (fields["v"] - 35) // 2 if fields["v"] >= 35 else None
        else:
            raise CoordinationError("Unsupported signed transaction type")
        sender = Account.recover_transaction(data).lower()
    except (IndexError, TypeError, ValueError) as error:
        raise CoordinationError("Invalid signed transaction") from error
    if fields["nonce"] != nonce or actual_chain != chain or sender != WALLET:
        raise CoordinationError("Signed transaction does not match the reserved wallet, chain and nonce")
    price = fields.get("maxFeePerGas", fields.get("gasPrice"))
    # The SDK writes the execution deposit into EVM value; both it and the
    # worst-case network gas must fit the same per-transaction cap.
    if (type(quoted_fee) is not int or fields["value"] != quoted_fee
            or fields["value"] + fields["gas"] * price > MAX_TRANSACTION_WEI):
        raise CoordinationError("Signed value or maximum gas is outside the reviewed fee cap")
    return "0x" + Web3.keccak(data).hex()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("begin", "complete", "inspect", "reconcile", "probe"))
    parser.add_argument("operation", nargs="?")
    args = parser.parse_args()
    try:
        coordinator = Coordinator(args.operation)
        if args.action == "begin":
            coordinator.begin()
        elif args.action == "complete":
            coordinator.complete("workflow-observed-completion:" + args.operation)
        elif args.action == "probe":
            operation = Coordinator("probe:" + os.environ["GITHUB_RUN_ID"])
            operation.begin()
            # A second client uses a different identity string but the same atomic Redis lock.
            try:
                Coordinator("conflict:" + os.environ["GITHUB_RUN_ID"]).begin()
            except CoordinationError as error:
                if str(error) != "busy":
                    raise
            else:
                raise CoordinationError("A concurrent probe unexpectedly acquired the shared lock")
            operation.complete("coordinator-probe-observed")
            try:
                operation.begin()
            except CoordinationError as error:
                if str(error) != "duplicate":
                    raise
            else:
                raise CoordinationError("Completed probe was replayed")
            if coordinator.request("inspect")["stage"] != "idle":
                raise CoordinationError("Probe lock did not release")
            print("Shared Redis reserve, conflict, completion and release verified in the probe namespace")
        else:
            result = coordinator.request(args.action)
            print(json.dumps(result, sort_keys=True))
    except (CoordinationError, KeyError, TypeError) as error:
        raise SystemExit(f"Transaction coordination stopped ({type(error).__name__})") from None


if __name__ == "__main__":
    main()
