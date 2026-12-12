"""Typed research proposals from independently verified zero-price routes."""

import argparse
import json
import os
import re
import sqlite3
import time
import urllib.error
import urllib.request
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from email.utils import parsedate_to_datetime
from pathlib import Path

from . import research_model
from .coordination import CoordinationError, Coordinator
from .sources import NoRedirect

BASE = "https://openrouter.ai/api/v1/"
MAX_CONTEXT = 8192
MIN_PROVIDER_RESERVE = 5
CATALOG_TTL = 6 * 3600
MODEL = re.compile(r"[a-z0-9][a-z0-9._-]{0,63}/[a-z0-9][a-z0-9._-]{0,95}:free")
FAMILIES = ("grouped-permutation", "serial-lane-masks")
DIAGNOSES = ("memory_exhaustion", "solver_timeout", "arithmetic_mismatch")
MAX_PRICE = dict.fromkeys(("prompt", "completion", "request", "image", "audio"), "0")


class ProviderError(RuntimeError):
    def __init__(self, reason, delay=0):
        super().__init__(reason)
        self.reason = reason
        self.delay = delay


def retry_delay(headers, now=None):
    now = time.time() if now is None else now
    delays = [60]
    for value, reset in ((headers.get("Retry-After"), False), (headers.get("X-RateLimit-Reset"), True)):
        if value and re.fullmatch(r"[0-9]{1,13}", value):
            number = int(value)
            if reset and number > 10**11:
                number //= 1000
            delays.append(max(0, number - int(now)) if reset else number)
        elif value and not reset:
            try:
                delays.append(round(parsedate_to_datetime(value).timestamp() - now))
            except (TypeError, ValueError, OverflowError):
                pass
    return min(86400, max(delays))


def request(resource, *, token=None, payload=None, timeout=20):
    if (resource, token is not None, payload is not None) not in {
        ("models", False, False), ("key", True, False), ("chat/completions", True, True)
    } and not (
        token is not None and payload is None and re.fullmatch(
            r"byok\?limit=1&workspace_id=[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", resource)
    ):
        raise ValueError("Unsupported provider operation")
    headers = {"Accept": "application/json", "User-Agent": "GenLayer-Agent-698"}
    if token is not None:
        headers["Authorization"] = "Bearer " + token
    if payload is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(BASE + resource, headers=headers,
                                 data=json.dumps(payload).encode() if payload is not None else None)
    limit = 2_000_000 if resource == "models" else 65_536
    try:
        with urllib.request.build_opener(NoRedirect()).open(req, timeout=timeout) as response:
            data = response.read(limit + 1)
        if len(data) > limit:
            raise ProviderError("response_limit")
        return json.loads(data)
    except urllib.error.HTTPError as error:
        code = error.code
        delay = retry_delay(error.headers or {}) if code == 429 else 0
        reason = {
            400: "unsupported_parameters", 401: "credential_unavailable", 402: "account_budget",
            403: "credential_unavailable", 404: "route_unavailable", 422: "unsupported_parameters",
            429: "rate_limited", 502: "provider_unavailable", 503: "provider_unavailable", 504: "provider_unavailable",
        }.get(code, "http_error")
        error.close()
        raise ProviderError(reason, delay) from None
    except (OSError, ValueError):
        raise ProviderError("transport_unavailable") from None


def zero(value):
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        return False
    try:
        return Decimal(str(value)).is_zero()
    except InvalidOperation:
        return False


def catalog_models(catalog):
    models = []
    if not isinstance(catalog, dict) or not isinstance(catalog.get("data"), list):
        return models
    for row in catalog["data"]:
        if not isinstance(row, dict) or not isinstance(row.get("id"), str) or not MODEL.fullmatch(row["id"]):
            continue
        rates, info, params = row.get("pricing"), row.get("architecture"), row.get("supported_parameters")
        if not isinstance(rates, dict) or not {"prompt", "completion"} <= rates.keys():
            continue
        # Reject conditional prices rather than assuming their applicability.
        if any(not zero(value) for name, value in rates.items() if name != "overrides") or rates.get("overrides") not in (None, []):
            continue
        if (not isinstance(info, dict) or not isinstance(info.get("input_modalities"), list)
                or "text" not in info["input_modalities"]
                or info.get("output_modalities") != ["text"] or not isinstance(params, list)
                or not {"response_format", "max_tokens"} <= set(p for p in params if isinstance(p, str))
                or type(row.get("context_length")) is not int or row["context_length"] < MAX_CONTEXT):
            continue
        models.append({"model": row["id"], "schema": "structured_outputs" in params, "context": row["context_length"]})
    # Identical aliases in a malformed catalog do not establish unambiguous pricing.
    return [row for row in models if sum(other.get("id") == row["model"] for other in catalog["data"]
            if isinstance(other, dict)) == 1]


def shared_capacity(key_info, key, send, owner_confirmed):
    # OpenRouter may prefer BYOK even with a free variant. Its provider price
    # ceiling cannot certify fees on the user's separate provider account.
    if owner_confirmed:
        return
    info = key_info.get("data")
    workspace = info.get("workspace_id") if isinstance(info,dict) else None
    if not isinstance(workspace,str) or not re.fullmatch(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}",workspace):
        raise ProviderError("byok_exclusion_unverified")
    try:
        routes = send("byok?limit=1&workspace_id="+workspace,token=key)
    except ProviderError:
        raise ProviderError("byok_exclusion_unverified") from None
    if not isinstance(routes,dict) or routes.get("data") != [] or routes.get("total_count") != 0:
        raise ProviderError("byok_exclusion_unverified")


def free_budget(reply):
    data = reply.get("data") if isinstance(reply, dict) else None
    quota = data.get("free_model_daily_requests") if isinstance(data, dict) else None
    if (not isinstance(quota, dict) or type(quota.get("limit")) is not int
            or type(quota.get("remaining")) is not int or not 0 <= quota["remaining"] <= quota["limit"]):
        raise ProviderError("free_quota_unconfirmed")
    return {field: quota[field] for field in ("limit", "remaining")}


def initialize(db):
    db.executescript("""
      CREATE TABLE IF NOT EXISTS model_catalog (
        singleton INTEGER PRIMARY KEY CHECK(singleton=1), checked_at INTEGER NOT NULL, routes TEXT NOT NULL
      );
      CREATE TABLE IF NOT EXISTS model_scores (
        model TEXT PRIMARY KEY, good INTEGER NOT NULL, checks INTEGER NOT NULL, checked_at INTEGER NOT NULL
      );
      CREATE TABLE IF NOT EXISTS model_sample (
        hour INTEGER PRIMARY KEY, checked_at INTEGER NOT NULL, report TEXT NOT NULL
      );
    """)


def available(db, now, query):
    saved = db.execute("SELECT checked_at,routes FROM model_catalog WHERE singleton=1").fetchone()
    if saved and 0 <= now - saved[0] < CATALOG_TTL:
        return json.loads(saved[1])
    routes = catalog_models(query("models"))
    with db:
        db.execute("INSERT OR REPLACE INTO model_catalog VALUES (1,?,?)", (now, json.dumps(routes, sort_keys=True)))
    return routes


def rank(db, routes):
    scores = {model: (good / checks, checks) for model, good, checks in
              db.execute("SELECT model,good,checks FROM model_scores") if checks > 0}
    return sorted(routes, key=lambda row: (-scores.get(row["model"], (0.5, 0))[0],
                                           -scores.get(row["model"], (0, 0))[1], not row["schema"], row["model"]))


def record_score(db, model, score, now):
    with db:
        db.execute("""INSERT INTO model_scores VALUES (?,?,3,?)
                   ON CONFLICT(model) DO UPDATE SET good=good+excluded.good,checks=checks+3,checked_at=excluded.checked_at""",
                   (model, score, now))


def benchmark(hour):
    a = 9 + hour % 17
    b = 5 + hour % 11
    # Non-constant fixtures follow from the UTC hour. No answers enter the prompt.
    clmul = 0
    for bit in range(b.bit_length()):
        if b & (1 << bit):
            clmul ^= a << bit
    task = (
        f"Compute ({a} * {b}) mod 29 and the carry-less binary product of the same two integers, in decimal. "
        "An isolated solver terminated after the kernel reported one cgroup OOM kill. "
        "Choose memory_exhaustion, solver_timeout, or arithmetic_mismatch to classify that result. "
        "Select a new decoder experiment. grouped-permutation uses a generated bit-permutation network. "
        "serial-lane-masks routes each input byte only once, splitting contributions at 18-bit lane boundaries. "
        "Return only a JSON object with keys residue (integer), carryless (integer), diagnosis (one listed string) "
        "and family (one listed family string)."
    )
    return task, (a*b % 29, clmul, "memory_exhaustion")


def payload(route, task, *, cloud):
    schema = {"type": "object", "additionalProperties": False,
              "required": ["residue", "carryless", "diagnosis", "family"], "properties": {
                  "residue": {"type": "integer"}, "carryless": {"type": "integer"},
                  "diagnosis": {"type": "string", "enum": list(DIAGNOSES)},
                  "family": {"type": "string", "enum": list(FAMILIES)},
              }}
    output = {"type": "json_schema", "json_schema": {"name": "research_probe", "strict": True, "schema": schema}}
    if not route["schema"]:
        output = {"type": "json_object"}
    body = {"model": route["model"], "messages": [
        {"role": "system", "content": "Return only typed public arithmetic and reviewer decisions in JSON."},
        {"role": "user", "content": task},
    ], "max_tokens": 384 if cloud else 192, "response_format": output}
    if cloud:
        body["provider"] = {"allow_fallbacks": False, "require_parameters": True,
                            "max_price": MAX_PRICE}
        body["usage"] = {"include": True}
    return body


def evaluate(reply, expected):
    try:
        value = json.loads(reply["choices"][0]["message"]["content"])
    except (KeyError, IndexError, TypeError, ValueError):
        raise ProviderError("invalid_output") from None
    if (not isinstance(value, dict) or set(value) != {"residue", "carryless", "diagnosis", "family"}
            or type(value["residue"]) is not int or type(value["carryless"]) is not int
            or not 0 <= value["residue"] <= 29 or not 0 <= value["carryless"] < 1024
            or value["diagnosis"] not in DIAGNOSES or value["family"] not in FAMILIES):
        raise ProviderError("invalid_output")
    score = sum(actual == wanted for actual, wanted in zip((value["residue"], value["carryless"], value["diagnosis"]), expected))
    return {"score": score, "checks": 3, "family": value["family"] if score >= 2 else None}


def audited(reply, model):
    usage = reply.get("usage") if isinstance(reply, dict) else None
    if (not isinstance(usage, dict) or not zero(usage.get("cost")) or reply.get("model") != model
            or reply.get("is_byok") is True or usage.get("is_byok") is True or ("cost_details" in usage and not isinstance(usage["cost_details"], dict))):
        raise ProviderError("billing_unconfirmed")
    if any(not zero(value) for value in usage.get("cost_details", {}).values()):
        raise ProviderError("billing_unconfirmed")


def cloud_plan(db, key, hour, coordinator, send=request, now=None, *, shared_only=False):
    tried = []
    result = {"provider": "openrouter", "state": "key_unavailable", "attempts": tried, "free_quota": None}
    if not key:
        return result
    now = int(time.time()) if now is None else now
    try:
        routes = rank(db, available(db, now, send))
        if not routes:
            result["state"] = "no_validated_free_route"
            return result
        key_info = send("key", token=key)
        quota = free_budget(key_info)
        result["free_quota"] = quota
        if quota["remaining"] <= MIN_PROVIDER_RESERVE:
            result["state"] = "provider_reserve"
            return result
        shared_capacity(key_info,key,send,shared_only)
        task, expected = benchmark(hour)
        for route in routes[:min(2, quota["remaining"] - MIN_PROVIDER_RESERVE)]:
            admitted = coordinator("research-charge", hour=hour)
            if admitted.get("state") != "reserved":
                result["state"] = admitted.get("state", "shared_quota_unavailable")
                return result
            model = route["model"]
            attempt = {"model": model, "state": "started", "cost": None}
            tried.append(attempt)
            try:
                reply = send("chat/completions", payload=payload(route, task, cloud=True), token=key, timeout=35)
                audited(reply, model)
                if coordinator("research-audit", hour=hour, delay=0, reason="response_audited").get("state") != "recorded":
                    raise ProviderError("billing_unconfirmed")
                attempt["cost"] = 0
                evaluation = evaluate(reply, expected)
                attempt.update(state="scored", **evaluation)
                record_score(db, model, evaluation["score"], now)
                if evaluation["family"]:
                    return {**result, "state": "verified_zero_cost", "model": model, **evaluation}
                result["state"] = "benchmark_below_gate"
            except ProviderError as error:
                attempt["state"] = result["state"] = error.reason
                if error.reason == "invalid_output":
                    record_score(db, model, 0, now)
                    continue
                if error.reason in {"rate_limited", "credential_unavailable"}:
                    coordinator("research-audit", hour=hour, delay=error.delay, reason=error.reason)
                    return result
                if error.reason in {"unsupported_parameters", "route_unavailable", "account_budget"}:
                    if coordinator("research-audit", hour=hour, delay=0, reason="response_audited").get("state") != "recorded":
                        result["state"] = "billing_unconfirmed"
                        return result
                    if error.reason != "account_budget":
                        continue
                    return result
                # A dropped response can hide an accepted request. Keep cloud routing fenced until reviewed.
                attempt["state"] = result["state"] = "billing_unconfirmed"
                coordinator("research-audit", hour=hour, delay=0, reason="billing_unconfirmed")
                return result
    except ProviderError as error:
        result["state"] = error.reason
    except CoordinationError:
        if result["state"] != "billing_unconfirmed":
            result["state"] = "shared_quota_unavailable"
    return result


def local_plan(hour, assets):
    task, expected = benchmark(hour)
    try:
        with research_model.local_server(assets) as send:
            response = send(payload({"model": research_model.LOCAL, "schema": True}, task, cloud=False))
        evaluation = evaluate(response, expected)
        return {"provider": "local", "model": research_model.LOCAL,
                "state": "scored" if evaluation["family"] else "benchmark_below_gate", **evaluation}
    except (research_model.Unavailable, ProviderError) as error:
        return {"provider": "local", "state": str(error)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("cloud", "local", "needed"))
    parser.add_argument("--hour", required=True, type=int)
    parser.add_argument("--db", required=True, type=Path)
    parser.add_argument("--assets", type=Path)
    parser.add_argument("--cloud-report", type=Path)
    args = parser.parse_args()
    now = int(time.time())
    with sqlite3.connect(args.db) as db:
        initialize(db)
        if args.mode == "needed":
            prior = db.execute("SELECT max(checked_at) FROM model_sample").fetchone()[0]
            print("yes" if prior is None or now-prior >= CATALOG_TTL else "no")
            return
        if args.mode == "local":
            result = local_plan(args.hour, args.assets)
            if args.cloud_report and args.cloud_report.is_file():
                result["cloud"] = json.loads(args.cloud_report.read_text())
        else:
            key = os.environ.pop("OPENROUTER_FREE_KEY", "").strip()
            result = cloud_plan(db,key,args.hour,Coordinator().request,
                                shared_only=os.environ.get("OPENROUTER_SHARED_ONLY")=="true")
        result["observed_at"] = datetime.now(UTC).isoformat()
        with db:
            db.execute("INSERT OR REPLACE INTO model_sample VALUES (?,?,?)",
                       (args.hour,now,json.dumps(result,sort_keys=True)))
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
