"""Pinned single-model references on the case-study evaluation splits (descriptive; no paired tests). No model calls.
KorQuAD 900 confirm (EM), HRM8K 400 confirm (accuracy), IFEval-Ko 292 confirm (strict); single A.X and single Qwen3-14B
(runs_r2/v21), plus logged tokens and summed call seconds where the fields exist, and missing-field counts.
Usage: python pinned_refs_r2.py -> out/pinned_refs_r2.json"""
import json, sys
sys.argv = sys.argv[:1]
import confirmatory_r2 as C
from pathlib import Path

HERE = Path(__file__).resolve().parent
V = C.RUNS / "v21"
RB = HERE.parent / "rbo_v3"


def summ(path, ids, key):
    R = C.by_id(path, ids, allow_extra=True)
    acc = sum(float(R[i][key] in (True, "True", 1, 1.0)) for i in ids) / len(ids)
    calls = [c for i in ids for c in R[i].get("calls", [])]
    miss_p = sum(1 for c in calls if c.get("prompt_tokens") is None)
    miss_s = sum(1 for c in calls if c.get("seconds") is None)
    tok = sum((c.get("prompt_tokens") or 0) + (c.get("output_tokens") or 0) for c in calls) / len(ids) if calls else None
    sec = sum(float(c.get("seconds") or 0) for c in calls) / len(ids) if calls else None
    return {"n": len(ids), "acc": acc, "calls": len(calls), "missing_prompt_tokens": miss_p, "missing_seconds": miss_s,
            "tokens_per_item": tok, "seconds_per_item": sec}


out = {}
_, sp = C.korquad_items(); kq = sorted(sp["confirm"])
for m in ("ax7", "qwen14"):
    out[f"korquad_single_{m}"] = summ(V / f"korquad_single21_{m}.jsonl", kq, "em")
hr = sorted(json.loads((RB / "SPLIT_HRM8K.json").read_text())["confirm"])
for m in ("ax7", "qwen14"):
    out[f"hrm8k_single_{m}"] = summ(V / f"hrm8k_single_{m}.jsonl", hr, "correct")
fi = sorted(C.ifeval_split()["confirm"])
for m in ("ax7", "qwen14"):
    out[f"ifeval_single_{m}"] = summ(V / f"ifeval_single_{m}.jsonl", fi, "strict")
(HERE / "out" / "pinned_refs_r2.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
for k, v in out.items():
    print(k, {kk: (round(vv, 3) if isinstance(vv, float) else vv) for kk, vv in v.items()})
