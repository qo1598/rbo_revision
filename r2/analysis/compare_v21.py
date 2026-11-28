"""R2 sensitivity: compare reruns (v2.1, v2 repro) with the stored locked v2 runs item by item (confirm split)."""
import json, sys
from math import comb
from pathlib import Path
B = Path(r"c:/rbov2/revision/rbo_v3")
conf = {"ifeval": set(json.loads((B / "SPLIT_IFEVAL.json").read_text())["confirm"]),
        "korquad": set(json.loads((B / "SPLIT_KORQUAD.json").read_text())["confirm"])}
def load(p):
    return {json.loads(l)["id"]: json.loads(l) for l in open(p, encoding="utf-8")}
def mcnemar(b, c):
    n = b + c
    return 1.0 if n == 0 else min(1.0, 2 * sum(comb(n, k) for k in range(min(b, c) + 1)) / 2 ** n)
def text(r): return r.get("text", r.get("answer"))
def score(r, task): return bool(r["strict"] if task == "ifeval" else r["em"])
pairs = [("ifeval", "runs/ifeval_rboT2_qwen8-ax7-qwen8-qwen8.jsonl", "runs_r2/v21/ifeval_rbo21T2_qwen8-ax7-qwen8-qwen8.jsonl", "v2.1 main"),
         ("ifeval", "runs/ifeval_rboT2_qwen8-ax7-qwen8-qwen8.jsonl", "runs_r2/repro_v2/ifeval_rboT2_qwen8-ax7-qwen8-qwen8.jsonl", "v2 repro main"),
         ("korquad", "runs/korquad_rbo_qwen8-ax7-qwen8-qwen8.jsonl", "runs_r2/v21/korquad_rbo21_qwen8-ax7-qwen8-qwen8.jsonl", "v2.1 main"),
         ("korquad", "runs/korquad_rbo_qwen8-ax7-qwen8-qwen8.jsonl", "runs_r2/repro_v2/korquad_rbo_qwen8-ax7-qwen8-qwen8.jsonl", "v2 repro main")]
out = {}
for task, a, b, lab in pairs:
    if not (B / b).exists():
        continue
    A, R = load(B / a), load(B / b)
    ids = [i for i in conf[task] if i in A and i in R]
    same = sum(text(A[i]) == text(R[i]) for i in ids)
    sa, sr = sum(score(A[i], task) for i in ids), sum(score(R[i], task) for i in ids)
    up = sum((not score(A[i], task)) and score(R[i], task) for i in ids)
    dn = sum(score(A[i], task) and not score(R[i], task) for i in ids)
    rec = {"n": len(ids), "identical_outputs": same, "identity_rate": round(same / len(ids), 4),
           "locked_acc": round(sa / len(ids), 4), "rerun_acc": round(sr / len(ids), 4), "rerun_wins": up, "rerun_losses": dn,
           "mcnemar_p": round(mcnemar(up, dn), 4)}
    if "v2.1" in lab:  # parser events in v2.1 traces
        ev = {"draft_unknown_items": 0, "draft_any_unknown": 0, "draft_unknown_with_known_fail": 0, "stop_checker_incomplete": 0, "recheck_unknown_rejects": 0}
        for i in ids:
            t = R[i]["trace"]
            d = next((s for s in t if s["step"] == "draft"), {})
            chk = d.get("check") or {}
            vals = list(chk.values()) if task == "ifeval" else [chk.get("llm")] if chk.get("llm", 0) is None else []
            unk = sum(v is None for v in vals)
            ev["draft_unknown_items"] += unk
            ev["draft_any_unknown"] += unk > 0
            ev["draft_unknown_with_known_fail"] += unk > 0 and any(v is False for v in vals)
            ev["stop_checker_incomplete"] += any(s.get("reason") == "checker_incomplete" for s in t)
            for s in t:
                if s["step"].startswith("revise") and not s.get("accepted") and isinstance(s.get("check"), dict) and any(v is None for v in s["check"].values()):
                    ev["recheck_unknown_rejects"] += 1
        rec["parser_events"] = ev
    out[f"{task} {lab}"] = rec
    print(task, lab, rec)
json.dump(out, open(r"c:/rbov2/revision/r2_analysis/compare_v21.json", "w"), indent=1)
