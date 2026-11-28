"""R2 E4 judging through each provider's own API (protocol change recorded in PROTOCOL_R2_v2_CHANGES.md, 2026-11-28,
made before any E4 judgment was collected).

Only the transport changes. r2_judge_e4.py and rbo_s_v1/gen_judge.py run unchanged: same three judges, rubric, prompts,
temperature 0 where the provider accepts it (see below), max_tokens 4000, both presentation orders, agreement rules, plan order, fail-closed rules and deadline.
This wrapper replaces, in judge_client, the URL, the provider model identifier and the key name of the three panel
judges, and reads keys from C:/rbov2/.env (into memory only; never printed or logged).

Temperature: claude-opus-5 and kimi-k3 reject temperature 0 on their own APIs; the parameter is omitted for them.
Budget: the gateway-credit calibration no longer applies. One "credit" is one micro-dollar (1e-6 USD). Each recorded call
is debited the list-price cost of a 95th-percentile September call of that judge (credits_per_call.json, written by
--init-rates); the cap is USD 80 (--cap 80000000). Actual cost is computed afterwards from the logged usage.
Usage: python r2_judge_e4_direct.py --probe
       python r2_judge_e4_direct.py --init-rates OUT_DIR
       python r2_judge_e4_direct.py OUT_DIR GCR_DIR --cap 80000000 [--drop-judge NAME]
"""
import sys, json
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "rbo_s_v1"))
import judge_client as JC

JC.ENV = Path(r"C:/rbov2/.env")
DIRECT = {
    "claude": {"url": "https://api.anthropic.com/v1/chat/completions", "model": "claude-opus-5", "key": "Anthropic_API_KEY"},
    "gemini": {"url": "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions", "model": "gemini-3.1-pro-preview", "key": "GOOGLE_API_KEY"},
    "kimi": {"url": "https://api.moonshot.ai/v1/chat/completions", "model": "kimi-k3", "key": "Moonshot_API_KEY"},
}
JC.JUDGES.update(DIRECT)

# The providers' APIs reject temperature 0 for claude-opus-5 ("temperature is deprecated for this model") and kimi-k3
# ("only 1 is allowed"), probed 2026-11-28; the parameter is omitted for these two (provider default), kept for gemini.
NO_TEMPERATURE = {"claude", "kimi"}
_orig_dumps = JC.json.dumps


class _JsonShim:
    """judge_client.chat builds its body with json.dumps; drop "temperature" for NO_TEMPERATURE judges only."""
    def __getattr__(self, name):
        return getattr(json, name)

    @staticmethod
    def dumps(obj, *a, **kw):
        if isinstance(obj, dict) and "messages" in obj and obj.get("model") in {DIRECT[j]["model"] for j in NO_TEMPERATURE}:
            obj = {k: v for k, v in obj.items() if k != "temperature"}
        return _orig_dumps(obj, *a, **kw)


JC.json = _JsonShim()

# Any HTTP error from a provider halts the run (resumable from the cache) instead of being stored as an unresolved
# judge label: a balance or quota error must not silently shrink the panel on the pairs being judged.
_orig_chat = JC.chat


import threading, time
# Moonshot's account tier allows 3 requests per minute for kimi-k3 (HTTP 429, 2026-11-28): kimi requests are spaced
# at least 21 s apart; a rate-limit 429 waits and is resent (up to 5 times) and is never stored as an answer.
MIN_GAP = {}  # 2026-11-28: account moved to Tier1; spacing (21 s at Tier0) removed
_lock = {j: threading.Lock() for j in MIN_GAP}
_last = {j: 0.0 for j in MIN_GAP}


def _send(judge, system, user, **kw):
    if judge in MIN_GAP:
        with _lock[judge]:
            wait = _last[judge] + MIN_GAP[judge] - time.time()
            if wait > 0:
                time.sleep(wait)
            _last[judge] = time.time()
    return _orig_chat(judge, system, user, **kw)


# Gemini: same model and endpoint, keys of several user-owned projects (user decision, 2026-11-28). When a key's daily
# request quota is exhausted (HTTP 429 "per_day"), the request is resent with the next key; nothing is stored for the
# refused request. All keys exhausted -> halt (resumable).
import re as _re
GEMINI_KEYS = sorted((m.group(1) for m in (_re.match(r"(GOOGLE_API_KEY\d+)=", l) for l in JC.ENV.read_text(encoding="utf-8").splitlines()) if m),
                     key=lambda k: int(k[len("GOOGLE_API_KEY"):]))  # every numbered key in .env, in order
_gk = {"i": 0}
DIRECT["gemini"]["key"] = GEMINI_KEYS[0]


def _halting_chat(judge, system, user, **kw):
    for attempt in range(6 + len(GEMINI_KEYS)):
        r = _send(judge, system, user, **kw)
        body = str(r.get("body", ""))
        if judge == "gemini" and r.get("error") == "HTTP 429" and "quota" in body.lower():  # body is truncated to 500 chars; "exceeded your current quota" comes first
            if _gk["i"] + 1 < len(GEMINI_KEYS):
                _gk["i"] += 1
                DIRECT["gemini"]["key"] = GEMINI_KEYS[_gk["i"]]
                print(f"gemini daily quota reached; switching to key #{_gk['i'] + 1}", flush=True)
                continue
            break
        rate = r.get("error") == "HTTP 429" and "rate_limit" in body
        if not rate or attempt == 5:
            break
        time.sleep(65)
    if str(r.get("error", "")).startswith("HTTP "):
        raise SystemExit(f"judge {judge} returned {r['error']}: {str(r.get('body', ''))[:300]}; run halted, rerun to resume")
    return r


JC.chat = _halting_chat

# list prices, USD per million tokens (input, output), checked 2026-11-28
PRICE = {"claude": (5.0, 25.0), "gemini": (2.0, 12.0), "kimi": (3.0, 15.0)}
# September panel calls on the same KoAlpaca outputs (rbo_s_v1/runs/judge_cache.jsonl): mean input, p95 output tokens
SEPT_TOKENS = {"claude": (980, 617), "gemini": (558, 431), "kimi": (833, 1314)}


def probe():
    for j in DIRECT:
        r = JC.chat(j, "You are a connectivity check.", 'Reply with exactly this JSON: {"ok": true}', max_tokens=2000)
        safe = {k: v for k, v in r.items() if k != "body"}
        if "body" in r:
            safe["body_head"] = r["body"][:300]
        print(j, json.dumps(safe, ensure_ascii=False))


def init_rates(out_dir):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    rates = {j: round((SEPT_TOKENS[j][0] * PRICE[j][0] + SEPT_TOKENS[j][1] * PRICE[j][1])) for j in DIRECT}  # micro-USD
    p = out_dir / "credits_per_call.json"
    if p.exists():
        raise SystemExit("ABORT: credits_per_call.json exists")
    p.write_text(json.dumps(rates, indent=1))
    print("micro-USD per call:", rates)


if __name__ == "__main__":
    if sys.argv[1:2] == ["--probe"]:
        probe()
    elif sys.argv[1:2] == ["--init-rates"]:
        init_rates(sys.argv[2])
    else:
        import r2_judge_e4 as E4
        assert E4.GJ.JC is JC
        E4.main()
