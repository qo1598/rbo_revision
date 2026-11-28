"""R2 Q-M5 (2026-10-27): validate the Appendix C approximation (embedded unstored text ~ producing call's recorded
output tokens; A.X text in a Qwen3 prompt scaled by 1.67) on IFEval-Ko confirm calls whose runtime prompt tokens were
logged by Ollama. Self-Refine critic/reviser (A.X in A.X) and RBO checker calls embedding the A.X draft in a Qwen3 prompt."""
import json, statistics, sys
from pathlib import Path
R = Path(__file__).resolve().parents[1] / "rbo_v3"; sys.path.insert(0, str(R)); sys.path.insert(0, str(R.parent / "manuscript_v3"))
import os; os.chdir(R)
import run_sr, rbo, score_ifeval as S
from reconstruct_prompt_tokens import n  # same tokenizers, chat templates and offsets as Appendix C
keys = json.loads((R / "SPLIT_IFEVAL.json").read_text())["confirm"]
P = {x["key"]: x["prompt"] for x in S.items()}
L = lambda f: {r["id"]: r for r in map(json.loads, open(R / "runs" / f"ifeval_{f}.jsonl", encoding="utf-8"))}
def summ(pairs):
    err = [(a - t) / t for a, t in pairs]
    return {"calls": len(pairs), "sum_logged": sum(t for _, t in pairs), "sum_approx": sum(a for a, _ in pairs),
            "total_rel_error": (sum(a for a, _ in pairs) - sum(t for _, t in pairs)) / sum(t for _, t in pairs),
            "median_abs_rel_error": statistics.median(abs(e) for e in err), "p90_abs_rel_error": sorted(abs(e) for e in err)[int(.9 * len(err))]}
out = {}
sr = L("sr_ax7"); pairs = {"critic": [], "reviser": []}
for k in keys:
    calls = sr[k]["calls"]; ans_t = crit_t = 0
    for c in calls:
        if c["role"] == "generator": ans_t = c["output_tokens"]
        elif c["role"] == "critic":
            pairs["critic"].append((n("ax7", run_sr.CRIT.format(prompt=P[k], answer="")) + ans_t, c["prompt_tokens"])); crit_t = c["output_tokens"]
        else:
            pairs["reviser"].append((n("ax7", run_sr.REV.format(prompt=P[k], answer="", crit="")) + ans_t + crit_t, c["prompt_tokens"])); ans_t = c["output_tokens"]
out["self_refine_critic"] = summ(pairs["critic"]); out["self_refine_reviser"] = summ(pairs["reviser"])
# Qwen3 checker prompt embedding the A.X draft: approx = template(answer="") + 1.67 * A.X generator output tokens
m = L("rboT2_qwen8-ax7-qwen8-qwen8"); pq = []
for k in keys:
    t = m[k]["trace"]; reqs = t[0]["reqs"]
    if not reqs: continue
    llm_idx = [i for i, q in enumerate(reqs, 1) if not q["tool"]]
    gen = next(c for c in m[k]["calls"] if c["role"] == "generator"); chk = [c for c in m[k]["calls"] if c["role"] == "checker"]
    if not llm_idx or not chk or chk[0].get("error"): continue
    tpl = rbo.CHECK.format(prompt=P[k], answer="", reqs="\n".join(f"{i}. {reqs[i-1]['desc']}" for i in llm_idx))
    pq.append((n("qwen8", tpl) + 1.67 * gen["output_tokens"], chk[0]["prompt_tokens"]))
out["qwen_checker_with_ax_draft_scaled_1.67"] = summ(pq)
print(json.dumps(out, indent=1))
json.dump(out, open(Path(__file__).with_suffix(".json"), "w"), indent=1)
