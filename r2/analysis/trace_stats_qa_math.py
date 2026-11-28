"""R2 (2026-10-27) trace statistics for HRM8K and KorQuAD RBO v2 confirmatory runs. No model calls.
Answers Q-S1, Q-S3, Q-M2. Source: revision/rbo_v3/runs/*.jsonl, confirm split keys from SPLIT_*.json."""
import json, sys, collections, math
from pathlib import Path
H = Path(__file__).resolve().parents[1] / "rbo_v3"
sys.path.insert(0, str(H))
def load(f, keys):
    d = {}
    for l in open(H / "runs" / f, encoding="utf-8"):
        r = json.loads(l); d[r["id"]] = r
    return {k: d[k] for k in keys}
def mcnemar(w, l):
    n = w + l; k = min(w, l)
    return min(1.0, 2 * sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n) if n else 1.0
out = {}
# ---- HRM8K
import rbo_math as M
items = {x["key"]: x for x in M.items()}
keys = M.split_keys("confirm")
R = load("hrm8k_rbo_qwen8-ax7-qwen8-qwen8.jsonl", keys)
S = load("hrm8k_single_ax7.jsonl", keys)
c = collections.Counter()
for k in keys:
    t = R[k]["trace"]; gold = items[k]["gold"]
    draft = next(s["answer"] for s in t if s["step"] == "draft")
    prog = next(s for s in t if s["step"] == "program")
    pv = prog["value"]
    revs = [s for s in t if s["step"].startswith("revise")]
    c["n"] += 1
    c["prog_value"] += pv is not None
    c["prog_correct"] += M.same(pv, gold)
    c["draft_correct"] += M.same(draft, gold)
    c["final_correct"] += R[k]["correct"]
    c["prog_status_" + prog["status"]] += 1
    c["rounds_attempted_%d" % len(revs)] += 1
    if draft is None: c["draft_unparsable"] += 1
    if draft is not None and pv is not None and not M.same(draft, pv):
        c["disagree"] += 1
        dc, pc = M.same(draft, gold), M.same(pv, gold)
        c["disagree_draft_right"] += dc; c["disagree_prog_right"] += pc; c["disagree_neither"] += (not dc and not pc)
        acc = any(s["accepted"] for s in revs)
        c["disagree_resolve_accepted"] += acc
        c["disagree_final_right"] += R[k]["correct"]
        if acc: c["accepted_right"] += R[k]["correct"]; c["accepted_from_right_draft"] += dc
        # ungated: take first-round reviser answer if parsable
        r1 = revs[0]["answer"] if revs else None
        c["disagree_ungated_right"] += M.same(r1 if r1 is not None else draft, gold)
    for s in revs:
        c["mode_" + s["mode"]] += 1; c["mode_%s_acc" % s["mode"]] += s["accepted"]
    # ungated overall: first revision candidate replaces answer when parsable
    r1 = revs[0]["answer"] if revs else None
    c["ungated_correct"] += M.same(r1 if (revs and r1 is not None) else (draft if not revs else draft), gold) if revs else R[k]["correct"]
    c["single_correct"] += S[k]["correct"]
out["hrm8k"] = dict(c)
# program-only vs single A.X McNemar
w = sum(1 for k in keys if M.same(next(s for s in R[k]["trace"] if s["step"]=="program")["value"], items[k]["gold"]) and not S[k]["correct"])
l = sum(1 for k in keys if not M.same(next(s for s in R[k]["trace"] if s["step"]=="program")["value"], items[k]["gold"]) and S[k]["correct"])
out["hrm8k"]["program_vs_singleAX_W_L_p"] = [w, l, mcnemar(w, l)]
# ---- KorQuAD
import rbo_qa as Q
kk = json.load(open(H / "SPLIT_KORQUAD.json"))["confirm"]
R = load("korquad_rbo_qwen8-ax7-qwen8-qwen8.jsonl", kk)
c = collections.Counter()
for k in kk:
    t = R[k]["trace"]; d = t[0]; ch = d["check"]
    c["n"] += 1; c["final_em"] += R[k]["em"]
    tools_ok = all(ch[x] for x in ("grounded", "short", "non_refusal"))
    c["draft_tools_fail"] += not tools_ok
    for x in ("grounded", "short", "non_refusal"): c["draft_fail_" + x] += not ch[x]
    c["draft_llm_" + str(ch["llm"])] += 1
    revs = [s for s in t if s["step"].startswith("revise")]
    c["rounds_attempted_%d" % len(revs)] += 1
    for s in revs:
        c["mode_" + s["mode"]] += 1; c["mode_%s_acc" % s["mode"]] += s["accepted"]
    stop = [s["reason"] for s in t if s["step"] == "stop"]
    if stop: c["stop_" + stop[0]] += 1
out["korquad"] = dict(c)
# KorQuAD ungated + per-branch EM needs gold; score draft and candidates
bank = {x["key"]: x for x in Q.items()}
from scorer import official_scores
c2 = collections.Counter()
for k in kk:
    t = R[k]["trace"]; revs = [s for s in t if s["step"].startswith("revise")]
    draft_em = official_scores(t[0]["answer"], bank[k]["answers"])["em"]
    c2["draft_em"] += draft_em
    if revs:
        r1 = revs[0]; e1 = official_scores(r1["answer"], bank[k]["answers"])["em"]
        c2["ungated_r1_em"] += e1
        key = r1["mode"] + ("_acc" if r1["accepted"] else "_rej")
        c2[key + "_n"] += 1; c2[key + "_draft_em"] += draft_em; c2[key + "_cand_em"] += e1
    else:
        c2["ungated_r1_em"] += draft_em
out["korquad"].update({"em_" + k: v for k, v in c2.items()})
print(json.dumps(out, indent=1, ensure_ascii=False))
json.dump(out, open(Path(__file__).with_suffix(".json"), "w"), indent=1)
