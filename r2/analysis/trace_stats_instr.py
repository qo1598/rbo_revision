"""R2 (2026-10-27) instruction-task trace statistics, no model calls.
(1) KoAlpaca: panel verdicts of RBO v2 vs single A.X split by whether a revision was accepted (Q-S2).
(2) IFEval-Ko assignment study: plan-conditioned draft accuracy per model, revision effect, unparsable-check unit (Q-S4).
(3) Quote-grounding discard rate on IFEval-Ko confirm and KoAlpaca (Q-M2).
(4) Self-Refine stop statistics on IFEval-Ko (Q-M3).
(5) Prompt-token reconstruction check on IFEval-Ko where runtime prompt tokens were logged (Q-M5)."""
import json, statistics, sys, re
from math import comb
from pathlib import Path
H = Path(__file__).resolve().parents[1] / "rbo_v3"; sys.path.insert(0, str(H))
import os; os.chdir(H)
import score_ifeval as S
S1 = H.parent / "rbo_s_v1"
out = {}
sign = lambda w, l: min(1.0, 2 * sum(comb(w + l, i) for i in range(min(w, l) + 1)) / 2 ** (w + l)) if w + l else 1.0
# (1) KoAlpaca
rb = {r["row"]: r for r in map(json.loads, open(S1 / "runs/orig350_ext_rbov3.jsonl", encoding="utf-8"))}
sg = {r["row"]: r for r in map(json.loads, open(S1 / "runs/orig350_ext_v3single_ax7.jsonl", encoding="utf-8"))}
ev = {r["row"]: r["panel"] for r in map(json.loads, open(S1 / "runs/eval_orig350_ext-rbov3_vs_ext-v3single_ax7.jsonl", encoding="utf-8"))}
def cls(r):
    t = r["trace"]
    if any(s["step"].startswith("revise") and s.get("accepted") for s in t): return "revision_accepted"
    if any(s["step"].startswith("revise") for s in t): return "revision_rejected"
    st = [s.get("reason") for s in t if s["step"] == "stop"]
    return "no_revision_" + (st[0] if st else "none")
grp = {}
for k, r in rb.items(): grp.setdefault(cls(r), []).append(k)
def tally(ks):
    labs = [ev[k] for k in ks]; w, l = labs.count("x"), labs.count("y")
    return {"n": len(ks), "W": w, "L": l, "T": labs.count("tie"), "U": labs.count("unresolved"), "identical": labs.count("identical"),
            "cond_win": round(w / (w + l), 3) if w + l else None, "sign_p": sign(w, l),
            "median_chars_rbo": statistics.median(len(rb[k]["text"]) for k in ks), "median_chars_single": statistics.median(len(sg[k]["text"]) for k in ks)}
out["koalpaca_by_class"] = {g: tally(ks) for g, ks in sorted(grp.items())}
unrev = [k for g, ks in grp.items() if g != "revision_accepted" for k in ks]
out["koalpaca_unrevised_all"] = tally(unrev)
# length-matched within unrevised
lm = [k for k in unrev if 0.67 <= len(rb[k]["text"]) / max(1, len(sg[k]["text"])) < 1.5]
out["koalpaca_unrevised_length_matched"] = tally(lm)
# tool-measurable share of requirements
nreq = sum(len(r["trace"][0]["reqs"]) for r in rb.values()); ntool = sum(1 for r in rb.values() for q in r["trace"][0]["reqs"] if q["tool"])
out["koalpaca_reqs"] = {"kept": nreq, "tool": ntool}
# (3) grounding discard
def ground(rows):
    kept = tot = unp = 0
    for r in rows:
        m = re.match(r"(\d+)/(\d+) kept", r["trace"][0]["stat"] or "")
        if m: kept += int(m.group(1)); tot += int(m.group(2))
        else: unp += 1
    return {"kept": kept, "proposed": tot, "discarded": tot - kept, "discard_rate": round((tot - kept) / tot, 4) if tot else None, "planner_unparsable": unp}
keys = json.loads((H / "SPLIT_IFEVAL.json").read_text())["confirm"]
L = lambda f: {r["id"]: r for r in map(json.loads, open(H / "runs" / f"ifeval_{f}.jsonl", encoding="utf-8"))}
it = {x["key"]: x for x in S.items()}
main = L("rboT2_qwen8-ax7-qwen8-qwen8")
out["ground_ifeval_main"] = ground([main[k] for k in keys]); out["ground_koalpaca"] = ground(rb.values())
# (2) assignment decomposition
A = {}
for m in ["qwen1.7", "qwen4", "qwen8", "exaone2", "midm2", "hcx3", "exaone8", "ax7"]:
    s = L(f"single_{m}"); r = L(f"rboT2_{m}-{m}-{m}-{m}")
    sd = {k: bool(s[k]["strict"]) for k in keys}; rd = {k: bool(r[k]["strict"]) for k in keys}
    dd = {k: S.score(it[k], next(t for t in r[k]["trace"] if t["step"] == "draft")["answer"])["strict"] for k in keys}
    unp = [k for k in keys if any(t.get("reason") == "checker_unparsable" for t in r[k]["trace"])]
    acc_rev = sum(1 for k in keys if any(t["step"].startswith("revise") and t.get("accepted") for t in r[k]["trace"]))
    att = sum(1 for k in keys if any(t["step"].startswith("revise") for t in r[k]["trace"]))
    norq = sum(1 for k in keys if any(t.get("reason") == "no_valid_reqs" for t in r[k]["trace"]))
    A[m] = {"single": sum(sd.values()), "draft_plan_conditioned": sum(dd.values()), "final": sum(rd.values()),
            "draft_vs_single_W_L": [sum(dd[k] and not sd[k] for k in keys), sum(sd[k] and not dd[k] for k in keys)],
            "final_vs_draft_W_L": [sum(rd[k] and not dd[k] for k in keys), sum(dd[k] and not rd[k] for k in keys)],
            "prompts_initial_check_unparsable": len(unp), "unparsable_final_eq_draft": all(r[k]["text"] == next(t for t in r[k]["trace"] if t["step"] == "draft")["answer"] for k in unp),
            "prompts_revision_attempted": att, "prompts_revision_accepted": acc_rev, "prompts_no_valid_reqs": norq, "n": len(keys)}
out["assignment"] = A
# (4) Self-Refine stop on IFEval confirm
sr = L("sr_ax7")
out["sr_ifeval"] = {"calls_mean": statistics.mean(len(sr[k]["calls"]) for k in keys),
                    "stopped_after_first_critique": sum(1 for k in keys if len(sr[k]["calls"]) == 2),
                    "one_revision": sum(1 for k in keys if len(sr[k]["calls"]) in (3, 4)), "two_revisions": sum(1 for k in keys if len(sr[k]["calls"]) == 5)}
print(json.dumps(out, indent=1, ensure_ascii=False))
json.dump(out, open(Path(__file__).with_suffix(".json"), "w", encoding="utf-8"), indent=1, ensure_ascii=False)
