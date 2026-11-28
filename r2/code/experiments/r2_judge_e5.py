#!/usr/bin/env python3
"""R2 E5 judging (RBO v1 Critiquer, R6.1; 2026-11-26).

Rubric, response schema and validation are imported byte-for-byte from the v1 mechanism judge
(v1/offline_parallel/mechanisms/openai_judging/collect_openai_mechanism_judgments.py), which judged the reported v1
with_Cr vs empty_Cr diagnostic with gpt-4.1-2025-04-14. Each unordered pair is judged in both presentation orders
(base: left = first arm; reciprocal: swapped). Pair rule (as in v1): both mapped labels must agree and neither may be
"unable"; disagreement, unable or a missing order stays unresolved (never a tie).

Judges
  gpt41 : gpt-4.1-2025-04-14, temperature 0, max_tokens 300, json_schema strict (the v1 judge configuration).
  luna  : gpt-6-luna (sensitivity judge). The model accepts only temperature 1 and max_completion_tokens, so it runs with
          the default temperature, reasoning_effort "medium" and max_completion_tokens 4000 (probed 2026-11-26).
Retries: at most 2 attempts per target, only for transport, rate-limit (429) or parse failures; a valid response is
binding. A configuration failure (HTTP 4xx other than 429, e.g. the model withdrawn) halts the run; the registered
fallback (luna for every pair, partial gpt-4.1 labels discarded) is applied in the analysis, not here.

Pairs, in this order; within a comparison by SHA-256("rbo-r2-e5|<comparison>|<seed>|<item>"):
  b_vs_c : forced Complex real critique (b) vs empty critique (c); seeds 1701-1703          (primary)
  d_vs_a : threshold one step lower (d) vs original routing (a); seed 1701                  (secondary)
  b_vs_a : forced Complex real critique (b) vs original routing (a); seed 1701              (secondary)
Byte-identical outputs need no call (outcome "identical").
Outputs: r2/e5/judging/<judge>/raw_events.jsonl and verdicts.jsonl (append-only; resumable). No win rates are printed.
Usage: python r2_judge_e5.py gpt41|luna [--probe] [--limit N] [--run-root r2/e5]
"""
from __future__ import annotations
import argparse, hashlib, importlib.util, json, os, time, urllib.error, urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location(
    "v1judge", HERE / "v1" / "offline_parallel" / "mechanisms" / "openai_judging" / "collect_openai_mechanism_judgments.py")
V1 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(V1)
ITEMS = HERE / "v1" / "primary_item_manifest.json"
ENDPOINT = "https://api.openai.com/v1/chat/completions"
JUDGES = {
    "gpt41": {"model": "gpt-4.1-2025-04-14", "params": {"temperature": 0, "max_tokens": 300}},
    "luna": {"model": "gpt-6-luna", "params": {"reasoning_effort": "medium", "max_completion_tokens": 4000}},
}
COMPARISONS = (("b_vs_c", "b", "c", (1701, 1702, 1703)), ("d_vs_a", "d", "a", (1701,)), ("b_vs_a", "b", "a", (1701,)))
MAX_ATTEMPTS = 2
DEADLINE_UTC = "2026-12-30T14:59:59+00:00"  # no judge attempt starts after 2026-12-30 23:59:59 KST


def past_deadline():
    import datetime as dt
    return dt.datetime.now(dt.timezone.utc) > dt.datetime.fromisoformat(DEADLINE_UTC)


def sha(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def append(path: Path, obj) -> None:
    with path.open("a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(obj, ensure_ascii=False, sort_keys=True) + "\n")


def load_arm(run_root: Path, arm: str) -> dict:
    out = {}
    p = run_root / arm / "pipeline_results.jsonl"
    if not p.exists():
        return out
    for line in p.read_text(encoding="utf-8").splitlines():
        r = json.loads(line)
        key = (int(r["seed"]), int(r["item_id"]))
        if key in out:
            raise SystemExit(f"ABORT: duplicate result {arm} {key}")
        out[key] = r
    return out


def call(judge: str, prompt: str):
    j = JUDGES[judge]
    body = {"model": j["model"], "messages": [{"role": "user", "content": prompt}],
            "response_format": {"type": "json_schema", "json_schema": {"name": "pairwise_judgment", "strict": True, "schema": V1.SCHEMA}},
            **j["params"]}
    req = urllib.request.Request(ENDPOINT, json.dumps(body).encode("utf-8"),
                                 {"Authorization": "Bearer " + os.environ["OPENAI_API_KEY"], "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=300) as r:
            raw = r.read()
        try:
            b = json.loads(raw)
            if not isinstance(b, dict):
                raise ValueError("envelope is not an object")
        except Exception as e:  # malformed envelope: retryable parse failure, logged
            return None, {"kind": "parse", "error": f"envelope {type(e).__name__}: {e}"[:300]}
    except urllib.error.HTTPError as e:
        kind = "rate_limit" if e.code == 429 else ("transport" if e.code >= 500 else "configuration")
        return None, {"kind": kind, "status": e.code, "error": e.read().decode("utf-8", "replace")[:500]}
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        return None, {"kind": "transport", "error": repr(e)[:500]}
    meta = {"returned_model": b.get("model"), "usage": b.get("usage"), "response_id": b.get("id")}
    try:
        text = b["choices"][0]["message"].get("content") or ""
        if not isinstance(text, str):
            raise TypeError("content is not a string")
    except Exception as e:  # malformed envelope: a retryable parse failure, logged
        return None, {**meta, "kind": "parse", "error": f"envelope {type(e).__name__}"}
    try:
        return V1.validate_result(json.loads(text)), meta
    except Exception as e:
        return None, {**meta, "kind": "parse", "error": f"{type(e).__name__}: {e}"[:300], "raw_text": text[:500]}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("judge", choices=sorted(JUDGES))
    ap.add_argument("--probe", action="store_true", help="synthetic non-study availability check only")
    ap.add_argument("--limit", type=int, default=0, help="stop after N unordered pairs (smoke tests)")
    ap.add_argument("--run-root", type=Path, default=HERE / "r2" / "e5")
    ap.add_argument("--items", choices=("primary", "smoke"), default="primary", help="smoke: pilot items, arm dirs smoke_<arm>")
    ap.add_argument("--final", action="store_true", help="final pass: record planned pairs whose outputs are absent as missing")
    a = ap.parse_args()
    if past_deadline():
        raise SystemExit("STOP: judging deadline reached")
    if a.probe:
        parsed, meta = call(a.judge, V1.RUBRIC.format(instruction="1+1은?", input_text="(별도 입력 없음)", left="2", right="3"))
        print(json.dumps({"judge": a.judge, "ok": parsed is not None, "returned_model": meta.get("returned_model"),
                          "kind": meta.get("kind"), "status": meta.get("status")}))
        return 0 if parsed is not None else 2
    out = a.run_root / ("judging" if a.items == "primary" else "judging_smoke") / a.judge
    out.mkdir(parents=True, exist_ok=True)
    raw_p, ver_p = out / "raw_events.jsonl", out / "verdicts.jsonl"
    attempts, done = {}, set()
    if raw_p.exists():
        for line in raw_p.read_text(encoding="utf-8").splitlines():
            r = json.loads(line)
            if r.get("event") == "configuration_halt":
                raise SystemExit(f"HALTED earlier ({r.get('status')}): {a.judge} is not resumed; the registered fallback applies")
            if "insufficient_quota" in str(r.get("error", "")):
                continue  # Change 2 (2026-11-28): an account-balance refusal is not a judge attempt
            attempts[r["target_id"]] = attempts.get(r["target_id"], 0) + 1
    if ver_p.exists():
        for line in ver_p.read_text(encoding="utf-8").splitlines():
            done.add(json.loads(line)["target_id"])
    src = ITEMS if a.items == "primary" else HERE / "v1" / "pilot_item_manifest.json"
    items = {int(x["id"]): x for x in json.loads(src.read_text(encoding="utf-8"))["items"]}
    arms = {k: load_arm(a.run_root, k if a.items == "primary" else f"smoke_{k}") for k in "abcd"}
    if a.items == "smoke":  # judge only the pilot items/seeds that both smoke arms produced
        have = set(arms["b"]) & set(arms["c"])
        items = {i: x for i, x in items.items() if any(k[1] == i for k in have)}
    n_pairs = 0
    for comp, x_arm, y_arm, seeds in COMPARISONS:
        keys = [(s, i) for s in seeds for i in items]
        if a.items == "smoke":
            keys = [k for k in keys if k in arms[x_arm] and k in arms[y_arm]]
        for s, i in sorted(keys, key=lambda k: sha(f"rbo-r2-e5|{comp}|{k[0]}|{k[1]}")):
            if a.limit and n_pairs >= a.limit:
                print("limit reached"); return 0
            pair_id = f"{comp}-s{s}-i{i}"
            X, Y = arms[x_arm].get((s, i)), arms[y_arm].get((s, i))
            if X is None or Y is None or X.get("status") != "ok" or Y.get("status") != "ok" or X.get("final") is None or Y.get("final") is None:
                # planned pair without two valid finals: recorded once as missing (never imputed); rerun picks it up if generated later
                if not a.final:  # missing outputs are recorded only in the final pass, after generation has ended
                    continue
                if pair_id + "-missing" not in done:
                    append(ver_p, {"target_id": pair_id + "-missing", "pair_id": pair_id, "comparison": comp, "seed": s, "item_id": i,
                                   "order": "none", "verdict": "missing_output",
                                   "x_status": None if X is None else X.get("status"), "y_status": None if Y is None else Y.get("status")})
                    done.add(pair_id + "-missing")
                continue
            n_pairs += 1
            if X["final"] == Y["final"]:
                if pair_id + "-identical" not in done:
                    append(ver_p, {"target_id": pair_id + "-identical", "pair_id": pair_id, "comparison": comp, "seed": s, "item_id": i,
                                   "order": "none", "verdict": "identical", "x_sha256": X["final_sha256"], "y_sha256": Y["final_sha256"]})
                    done.add(pair_id + "-identical")
                continue
            item = items[i]
            for order, left, right in (("base", X, Y), ("reciprocal", Y, X)):
                tid = f"{pair_id}-{order}"
                if tid in done:
                    continue
                prompt = V1.RUBRIC.format(instruction=item["instruction"], input_text=item.get("input") or "(별도 입력 없음)",
                                          left=left["final"], right=right["final"])
                while attempts.get(tid, 0) < MAX_ATTEMPTS:
                    if past_deadline():
                        raise SystemExit("STOP: judging deadline reached; remaining targets stay missing")
                    attempts[tid] = attempts.get(tid, 0) + 1
                    t0 = time.time()
                    parsed, meta = call(a.judge, prompt)
                    event = {"target_id": tid, "attempt": attempts[tid], "seconds": round(time.time() - t0, 2),
                             "prompt_sha256": sha(prompt), **{k: v for k, v in meta.items() if k != "raw_text"}, "ok": parsed is not None}
                    if parsed is None:
                        append(raw_p, event)
                        if "insufficient_quota" in str(meta.get("error", "")):
                            # Change 2 (2026-11-28): account balance exhausted -> halt; the target is retried on resume
                            raise SystemExit(f"HALT: {a.judge} account balance exhausted; add credits and rerun to resume")
                    if parsed is not None:
                        lab = parsed["verdict"]
                        mapped = {"left": "x" if order == "base" else "y", "right": "y" if order == "base" else "x"}.get(lab, lab)
                        append(ver_p, {"target_id": tid, "pair_id": pair_id, "comparison": comp, "seed": s, "item_id": i,
                                       "order": order, "verdict": lab, "mapped": mapped, "reason": parsed["reason"],
                                       "x_arm": x_arm, "y_arm": y_arm, "x_sha256": X["final_sha256"], "y_sha256": Y["final_sha256"],
                                       "returned_model": meta.get("returned_model"), "usage": meta.get("usage")})
                        append(raw_p, event)  # the binding verdict is written first, then its ledger event
                        done.add(tid)
                        break
                    if meta.get("kind") == "configuration":
                        append(raw_p, {"target_id": tid, "event": "configuration_halt", "status": meta.get("status")})
                        raise SystemExit(f"HALT: {a.judge} configuration failure (status {meta.get('status')}); apply the registered fallback")
                    time.sleep(10 * attempts[tid])
        print(f"{comp}: processed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
