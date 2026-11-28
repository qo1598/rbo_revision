"""R2 E3 (IFEval-Ko, secondary budget comparison): best-of-N with an A.X planner and a code tool selector (2026-11-26).

Per item: one Planner call (A.X, the v2.1 planner prompt with the quote guard, rbo21.PLAN / plan_reqs), then N_MAX = 10
Generator samples from A.X with the RBO generator prompt (requirements shown; the raw prompt if no requirement survives):
sample 0 greedy (temperature 0, seed 0, as every RBO call), samples 1..9 temperature 0.7 with seeds 1..9.
Selector (code only, no model call): number of tool-measured requirements passed (rbo21.measure); ties -> the earliest
sample. BoN-N for N = 1..10 is computed afterwards from the first N samples (nested), so one run gives every N.
No dataset labels or official scorer are used for selection; official scores of all samples are stored for analysis only.
Tokens: planner + the first N generator samples (prompt + output, Ollama counts); the selector uses no tokens.
Usage (through run_r2.py): python run_r2.py r2_bon SUBDIR SPLIT P G [LIMIT]
"""
import sys, json
import rbo21 as V
import score_ifeval as S
from common import HERE, RUNS, chat, journal

N_MAX, TEMP = 10, 0.7


def tool_passes(reqs, text):
    n = 0
    for r in reqs:
        if r["tool"]:
            ms = [V.measure(t["name"], t.get("args") or {}, text) for t in r["tool"]]
            n += all(m is not None and m[1] for m in ms)
    return n


def select(samples, N):
    """Index of the selected sample among the first N (max tool passes, ties -> earliest)."""
    best = 0
    for i in range(1, N):
        if samples[i]["tool_passes"] > samples[best]["tool_passes"]:
            best = i
    return best


def main():
    split, P, G = sys.argv[1:4]
    limit = int(sys.argv[4]) if len(sys.argv) > 4 else 0  # smoke tests only (dev split)
    keys = json.loads((HERE / "SPLIT_IFEVAL.json").read_text())[split]
    keys = set(sorted(keys)[:limit] if limit else keys)
    name = f"bon_{P}-{G}"
    done, add = journal(RUNS / f"ifeval_{name}.jsonl")
    for x in S.items():
        if x["key"] not in keys or x["key"] in done:
            continue
        calls = []

        def call(role, mkey, content, max_tokens=None, fmt=None, temperature=0.0, seed=0):
            kw = {"temperature": temperature, "seed": seed, "fmt": fmt}
            if max_tokens:
                kw["max_tokens"] = max_tokens
            try:
                r = chat(mkey, [{"role": "user", "content": content}], **kw)
            except Exception as e:  # as in rbo21: a failed call yields "" (scored as a failure)
                calls.append({"role": role, "model": mkey, "seed": seed, "error": str(e)[:200], "prompt_tokens": None, "output_tokens": None, "seconds": 0})
                return ""
            calls.append({"role": role, "model": mkey, "seed": seed, "prompt_tokens": r["prompt_tokens"],
                          "output_tokens": r["output_tokens"], "done_reason": r.get("done_reason"), "seconds": r["seconds"]})
            return r["text"]

        raw = call("planner", P, V.PLAN.replace("<<PROMPT>>", x["prompt"]), 1000, "json")
        reqs, pstat = V.plan_reqs(raw, x["prompt"])
        rtxt = "\n".join(f"- {r['desc']}" for r in reqs)
        gp = V.GEN.format(prompt=x["prompt"], reqs=rtxt) if reqs else x["prompt"]
        samples = []
        for i in range(N_MAX):
            text = call("generator", G, gp, temperature=0.0 if i == 0 else TEMP, seed=i)
            samples.append({"seed": i, "text": text, "tool_passes": tool_passes(reqs, text), **S.score(x, text)})
        bon = {}
        for N in range(1, N_MAX + 1):
            j = select(samples, N)
            tok = sum((c["prompt_tokens"] or 0) + (c["output_tokens"] or 0) for c in calls[: 1 + N])
            bon[N] = {"selected": j, "strict": samples[j]["strict"], "loose": samples[j]["loose"], "tokens": tok}
        add({"id": x["key"], "policy": name, "plan": {"raw": raw, "reqs": reqs, "stat": pstat},
             "n_tool_reqs": sum(bool(r["tool"]) for r in reqs), "samples": samples, "bon": bon, "calls": calls})
    print(name, len([k for k in keys if k in done]), "items written")  # no accuracy is printed during generation

if __name__ == "__main__":
    main()
