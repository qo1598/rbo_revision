"""Post hoc, descriptive: does the planner note contain a gold answer string? (reviewer-anticipated answer-leak check, 2026-11-28)
For each fresh QA bank, the E2b planner note (shared by all arms) is searched for any normalized gold answer (pinned KorQuAD
normalizer, substring match). Draft EM (E2b 'none' arm) and single-generator EM are compared within notes with and without a
gold string. Substring matching misses partial or paraphrased cues, so a 'no gold' note can still carry useful clues.
Usage: python plan_leak_check_r2.py  -> out/plan_leak_check_r2.json
"""
import json, sys
sys.argv = sys.argv[:1]
import confirmatory_r2 as C
sys.path.insert(0, str(C.REV / "experiments/klue_objective/prelaunch"))
from scorer import normalize

out = {}
for bank in ("tydi", "kqtrain"):
    items, E, S = C.bank_items(bank), C.qa_arm(bank, "e2b"), C.qa_arm(bank, "single")
    res = {}
    for i in sorted(items):
        leak = any(normalize(g) and normalize(g) in normalize(E[i]["plan"]) for g in items[i]["answers"])
        r = res.setdefault("gold_in_plan" if leak else "no_gold_in_plan", {"n": 0, "draft_em": 0.0, "single_em": 0.0})
        r["n"] += 1
        r["draft_em"] += float(E[i]["arms"]["none"]["em"])
        r["single_em"] += C.em_of(S[i]["answer"] if "answer" in S[i] else S[i]["text"], items[i])
    for r in res.values():
        r["draft_acc"], r["single_acc"] = r["draft_em"] / r["n"], r["single_em"] / r["n"]
        r["draft_minus_single_pt"] = 100 * (r["draft_acc"] - r["single_acc"])
    out[bank] = res
(C.Path(__file__).resolve().parent / "out" / "plan_leak_check_r2.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
print(json.dumps(out, indent=1))
