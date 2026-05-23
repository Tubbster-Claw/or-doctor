#!/usr/bin/env python3
"""or-doctor — OpenRouter model validator CLI.

Verify your OPENROUTER_API_KEY, list valid model IDs by family, and smoke-test
a specific model before you bake it into your stack. Built after one too many
`400 - "<id> is not a valid model ID"` errors when configs go stale.

Usage:
  or-doctor key                          # Verify OPENROUTER_API_KEY works
  or-doctor models [pattern]             # List models, filter by substring
  or-doctor check <model_id>             # Validate ID + show pricing + 1-tok smoke test
  or-doctor smoke <model_id> [--prompt P] [--max-tokens N]
                                         # Send a real call and show response

Env:
  OPENROUTER_API_KEY    required for `key`, `check`, and `smoke` (not `models`)
  OR_DOCTOR_BASE_URL    override (default: https://openrouter.ai/api/v1)
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request

DEFAULT_BASE = "https://openrouter.ai/api/v1"
USER_AGENT = "or-doctor/0.2 (+https://github.com/Tubbster-Claw/or-doctor)"


def _base() -> str:
    return os.environ.get("OR_DOCTOR_BASE_URL", DEFAULT_BASE).rstrip("/")


def _key_or_exit() -> str:
    raw = os.environ.get("OPENROUTER_API_KEY")
    key = raw.strip() if raw else ""
    if not key:
        print("ERROR: OPENROUTER_API_KEY is not set.", file=sys.stderr)
        sys.exit(2)
    return key


def _request(path: str, *, key: str | None = None, payload: dict | None = None) -> dict:
    """Make an HTTP call and always return a dict.

    On success: parsed JSON (wrapped if not a dict).
    On failure: a dict with `_error` set, plus `_http_status` when available.
    Callers MUST check for `_error` or `_http_status` before treating the
    response as a real API payload.
    """
    url = f"{_base()}{path}"
    headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    data = None
    if payload is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            raw = resp.read().decode("utf-8")
            try:
                parsed = json.loads(raw)
            except json.JSONDecodeError as e:
                return {"_error": f"invalid JSON from {url}: {e}", "_raw": raw[:500]}
            if not isinstance(parsed, dict):
                return {"_data": parsed}
            return parsed
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")
        try:
            parsed = json.loads(body)
            if isinstance(parsed, dict):
                parsed.setdefault("_http_status", e.code)
                return parsed
            return {"_http_status": e.code, "_data": parsed}
        except json.JSONDecodeError:
            return {"_http_status": e.code, "_raw": body[:500]}
    except urllib.error.URLError as e:
        return {"_error": f"network error: {e.reason}"}
    except (TimeoutError, OSError) as e:
        return {"_error": f"connection error: {e}"}


def _print_request_error(prefix: str, out: dict) -> None:
    if "_error" in out:
        print(f"{prefix}: {out['_error']}", file=sys.stderr)
        return
    status = out.get("_http_status", "?")
    print(f"{prefix} (HTTP {status})", file=sys.stderr)
    err = out.get("error")
    if isinstance(err, dict):
        msg = err.get("message")
        if msg:
            print(f"   {msg}", file=sys.stderr)
    elif err:
        print(f"   {err}", file=sys.stderr)
    elif "_raw" in out:
        print(f"   {out['_raw']}", file=sys.stderr)


def cmd_key(_args) -> int:
    key = _key_or_exit()
    out = _request("/credits", key=key)
    if "_error" in out or "_http_status" in out:
        _print_request_error("❌ key check failed", out)
        return 1
    credits = out.get("data", out)
    total = credits.get("total_credits")
    used = credits.get("total_usage")
    print("✅ key works")
    if total is not None and used is not None:
        print(f"   credits: ${used:.4f} used / ${total:.4f} total (${total - used:.4f} remaining)")
    return 0


def cmd_models(args) -> int:
    out = _request("/models")
    if "_error" in out or "_http_status" in out:
        _print_request_error("❌ failed to fetch model catalog", out)
        return 1
    models = out.get("data", [])
    pat = (args.pattern or "").lower()
    matches = [m for m in models if pat in m.get("id", "").lower()] if pat else models
    matches.sort(key=lambda m: m.get("id", ""))
    if not matches:
        print(f"No models matched '{args.pattern}'.", file=sys.stderr)
        return 1
    width = max(len(m.get("id", "")) for m in matches)
    print(f"{'model_id':<{width}}  in $/Mtok   out $/Mtok  ctx")
    for m in matches:
        mid = m.get("id", "")
        p = m.get("pricing", {}) or {}
        in_p = float(p.get("prompt", 0)) * 1_000_000
        out_p = float(p.get("completion", 0)) * 1_000_000
        ctx = m.get("context_length", "?")
        print(f"{mid:<{width}}  {in_p:>9.4f}   {out_p:>9.4f}  {ctx}")
    print(f"\n{len(matches)} model(s).")
    return 0


def cmd_check(args) -> int:
    out = _request("/models")
    if "_error" in out or "_http_status" in out:
        _print_request_error("❌ failed to fetch model catalog", out)
        return 1
    models = out.get("data", [])
    match = next((m for m in models if m.get("id") == args.model_id), None)
    if not match:
        print(f"❌ model id '{args.model_id}' is NOT in OpenRouter's catalog.")
        seed = args.model_id.split("/")[-1].split("-")[0].lower()
        suggestions = [
            mid for mid in (m.get("id", "") for m in models)
            if mid and seed in mid.lower()
        ][:5]
        if suggestions:
            print("   Closest matches:")
            for s in suggestions:
                print(f"     {s}")
        return 1
    p = match.get("pricing", {}) or {}
    print(f"✅ '{args.model_id}' is in the catalog")
    print(f"   context: {match.get('context_length', '?')} tokens")
    print(f"   pricing: ${float(p.get('prompt', 0)) * 1_000_000:.4f} in / ${float(p.get('completion', 0)) * 1_000_000:.4f} out  per Mtok")
    if match.get("description"):
        print(f"   desc: {match['description'][:160]}")
    if args.no_smoke:
        return 0
    key = _key_or_exit()
    print("\n   Running smoke test...")
    return _smoke(key, args.model_id, "reply with one word: ok", 5)


def cmd_smoke(args) -> int:
    key = _key_or_exit()
    return _smoke(key, args.model_id, args.prompt, args.max_tokens)


def _smoke(key: str, model_id: str, prompt: str, max_tokens: int) -> int:
    out = _request(
        "/chat/completions",
        key=key,
        payload={
            "model": model_id,
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": max_tokens,
        },
    )
    if "_error" in out or "_http_status" in out:
        _print_request_error("   ❌ smoke FAILED", out)
        return 1
    choices = out.get("choices") or []
    if not choices:
        print(f"   ❌ smoke FAILED: response had no choices: {out}", file=sys.stderr)
        return 1
    content = (choices[0].get("message") or {}).get("content", "")
    usage = out.get("usage", {})
    print(f"   ✅ smoke OK — response: {content!r}")
    if usage:
        print(f"      tokens: in={usage.get('prompt_tokens', '?')} out={usage.get('completion_tokens', '?')}")
    return 0


def _positive_int(s: str) -> int:
    try:
        n = int(s)
    except ValueError:
        raise argparse.ArgumentTypeError(f"must be an integer, got {s!r}")
    if n < 1:
        raise argparse.ArgumentTypeError(f"must be >= 1, got {n}")
    return n


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="or-doctor", description="OpenRouter model validator")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("key", help="verify OPENROUTER_API_KEY works").set_defaults(func=cmd_key)

    p_models = sub.add_parser("models", help="list models, optional substring filter")
    p_models.add_argument("pattern", nargs="?", help="substring to filter model IDs")
    p_models.set_defaults(func=cmd_models)

    p_check = sub.add_parser("check", help="validate model ID + show pricing + smoke test")
    p_check.add_argument("model_id")
    p_check.add_argument("--no-smoke", action="store_true",
                         help="skip the smoke test (catalog-only validation, no API key needed)")
    p_check.set_defaults(func=cmd_check)

    p_smoke = sub.add_parser("smoke", help="send a real call to a model and show response")
    p_smoke.add_argument("model_id")
    p_smoke.add_argument("--prompt", default="reply with one word: ok")
    p_smoke.add_argument("--max-tokens", type=_positive_int, default=20)
    p_smoke.set_defaults(func=cmd_smoke)

    args = p.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
