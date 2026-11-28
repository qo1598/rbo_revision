"""Per-bank detection confusion counts for the shared-draft QA controllers (E2b), same definitions as
confirmatory_r2.e2b() (flag on the draft = prediction that the draft is wrong; unknown sLM verdict = no flag).
Descriptive (post hoc split of a registered pooled analysis). No model calls.
Usage: python e2b_perbank_detection_r2.py -> out/e2b_perbank_detection_r2.json"""
import json, sys
sys.argv = sys.argv[:1]
import confirmatory_r2 as C
from pathlib import Path

out = {}
for bank in ("tydi", "kqtrain"):
    arm = C.qa_arm(bank, "e2b")
    F = []
    for i, r in arm.items():
        tc = r["arms"]["tool"]["trace"][0]["check"]
        v = r["arms"]["slm"]["trace"][0]["llm"]
        F.append({"code": not all(tc[c] for c in ("grounded", "short", "non_refusal")), "slm": v is False,
                  "unk": v is None, "wrong": not float(r["arms"]["none"]["em"])})
    res = {"n": len(F), "wrong_drafts": sum(f["wrong"] for f in F), "slm_unknown": sum(f["unk"] for f in F)}
    for flag in ("code", "slm"):
        tp = sum(f[flag] and f["wrong"] for f in F); fp = sum(f[flag] and not f["wrong"] for f in F)
        fn = sum((not f[flag]) and f["wrong"] for f in F)
        res[flag] = {"tp": tp, "fp": fp, "fn": fn, "precision": tp / (tp + fp) if tp + fp else None,
                     "precision_ci": C.cp(tp, tp + fp), "recall": tp / (tp + fn), "recall_ci": C.cp(tp, tp + fn)}
    out[bank] = res
p = Path(__file__).resolve().parent / "out" / "e2b_perbank_detection_r2.json"
p.write_text(json.dumps(out, indent=1), encoding="utf-8")
for b, r in out.items():
    print(b, r["n"], r["wrong_drafts"], "unk", r["slm_unknown"], {k: (r[k]["tp"], r[k]["fp"], r[k]["fn"], round(r[k]["precision"], 3), round(r[k]["recall"], 3)) for k in ("code", "slm")})
