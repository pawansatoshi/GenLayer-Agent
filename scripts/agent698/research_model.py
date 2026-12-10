"""Structured proposals from pinned local weights or explicitly zero-priced routes."""

import json
import os
import subprocess  # nosec B404
import time
import urllib.error
import urllib.request
from contextlib import contextmanager
from decimal import Decimal, InvalidOperation

from .sources import NoRedirect

ROUTES = ("google/gemma-4-26b-a4b-it:free", "liquid/lfm-3-1.7b:free")
LOCAL = "qwen2.5-0.5b"
OPENROUTER = "https://openrouter.ai/api/v1/"
LOOPBACK = "http://127.0.0.1:19698/"
REASONS = ("fewer_products", "carry_margin", "wider_coverage", "baseline_comparison")


class Unavailable(RuntimeError):
    """The provider supplied no admissible structured proposal."""


def request(url, payload=None, token=None, *, timeout=20):
    cloud_endpoint = OPENROUTER + "chat/completions"
    if url not in {OPENROUTER + "models", cloud_endpoint, LOOPBACK + "health", LOOPBACK + "v1/chat/completions"}:
        raise ValueError("Research provider endpoint is outside the allowlist")
    if token is not None and url != cloud_endpoint:
        raise ValueError("Inference credential may only reach the free provider endpoint")
    headers = {"Accept": "application/json", "User-Agent": "GenLayer-Agent-698"}
    if token is not None:
        headers["Authorization"] = "Bearer " + token
    if payload is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=None if payload is None else json.dumps(payload).encode(), headers=headers)
    try:
        with urllib.request.build_opener(NoRedirect()).open(req, timeout=timeout) as response:
            data = response.read(2_000_001)
            if len(data) > 2_000_000:
                raise Unavailable("response_limit")
            return json.loads(data)
    except urllib.error.HTTPError as error:
        raise Unavailable("rate_limited" if error.code == 429 else "http_error") from None
    except (OSError, ValueError):
        raise Unavailable("unreachable") from None


def free_routes(catalog):
    available = set()
    if not isinstance(catalog, dict) or not isinstance(catalog.get("data"), list):
        return []
    for item in catalog["data"]:
        if not isinstance(item, dict) or item.get("id") not in ROUTES:
            continue
        pricing = item.get("pricing")
        try:
            zero = (isinstance(pricing, dict) and {"prompt", "completion"} <= pricing.keys()
                    and all(Decimal(str(rate)).is_zero() for rate in pricing.values()))
        except InvalidOperation:
            zero = False
        supported = item.get("supported_parameters")
        if zero and isinstance(supported, list) and "response_format" in supported:
            available.add(item["id"])
    return [model for model in ROUTES if model in available]


def proposal_schema(candidates):
    return {
        "type": "object", "additionalProperties": False, "required": ["design", "reason"],
        "properties": {"design": {"type": "string", "enum": list(candidates)},
                       "reason": {"type": "string", "enum": list(REASONS)}},
    }


def validated_response(reply, candidates):
    try:
        value = json.loads(reply["choices"][0]["message"]["content"])
    except (KeyError, IndexError, TypeError, ValueError):
        raise Unavailable("invalid_output") from None
    if (not isinstance(value, dict) or set(value) != {"design", "reason"}
            or value["design"] not in candidates or value["reason"] not in REASONS):
        raise Unavailable("invalid_output")
    return value


def choose(model, candidates, send, *, cloud=False, frontier=None, measured=()):
    competition = (
        f"The latest-final accepted program costs {frontier['best_gas']} gas; the next cutoff is {frontier['cutoff']}. "
        if frontier else "Live accepted gas is unavailable. "
    )
    previous = "Verified corpus comparisons: " + ", ".join(measured) + ". " if measured else ""
    prompt = (
        "Choose one untested design. 4-bit digits use 16 word products and add four masked bit corrections. "
        "5-bit digits use 25 products, 6-bit digits use 36, and 7-bit digits use 49. Smaller digits leave "
        f"less carry margin. {competition}Official whole-program equivalence is required. {previous}"
        f"Choose the most informative next proof-first experiment from {', '.join(candidates)}. "
        "Give one reason using the schema."
    )
    messages = [
        {"role": "system", "content": "You rank experiments for a carry-less EVM multiplication kernel. Output only the required JSON."},
        {"role": "user", "content": prompt},
    ]
    response = {"type": "json_schema", "json_schema": {"name": "research_plan", "strict": True, "schema": proposal_schema(candidates)}}
    payload = {"model": model, "messages": messages, "response_format": response, "max_tokens": 96, "temperature": 0}
    if cloud:
        payload["provider"] = {"allow_fallbacks": False, "require_parameters": True}
        payload["usage"] = {"include": True}
    reply = send(payload)
    if cloud:
        usage = reply.get("usage") if isinstance(reply, dict) else None
        cost = usage.get("cost") if isinstance(usage, dict) else None
        if type(cost) not in {int, float} or cost != 0 or reply.get("model") != model:
            raise Unavailable("pricing_unconfirmed")
    return validated_response(reply, candidates)


@contextmanager
def local_server(directory):
    executable = directory / "llama-b13098" / "llama-server"
    weights = directory / "model.gguf"
    if not executable.is_file() or not weights.is_file():
        raise Unavailable("weights_unavailable")
    args = [str(executable), "-m", str(weights), "--host", "127.0.0.1", "--port", "19698", "-ngl", "0",
            "-t", "2", "-c", "1536", "--parallel", "1", "--no-webui", "--alias", LOCAL]
    # The child only receives the runtime environment, not API or GitHub credentials.
    with subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,  # nosec B603
                          env={"PATH": os.defpath, "LANG": "C.UTF-8"}) as process:
        try:
            deadline = time.monotonic() + 35
            while time.monotonic() < deadline and process.poll() is None:
                try:
                    status = request(LOOPBACK + "health", timeout=2)
                    if isinstance(status, dict) and status.get("status") == "ok":
                        break
                except Unavailable:
                    pass
                time.sleep(1)
            else:
                raise Unavailable("local_start_failed")
            yield lambda payload: request(LOOPBACK + "v1/chat/completions", payload)
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=4)
                except subprocess.TimeoutExpired:
                    process.kill()
