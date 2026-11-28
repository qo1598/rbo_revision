"""Selective activation (R7.9), QA trigger, as fixed in PROTOCOL_R2_v2.md Section 8 (simulation, descriptive, post hoc labelled).
Trigger: if all code checks (grounded, short, non_refusal) pass on the draft, the draft is final (sLM judgment and repair
skipped); otherwise the stored v2.1 trace is followed. Tokens = prompt + output tokens of the calls on the followed path.
- Manuscript bank: KorQuAD v2.1 main configuration (runs_r2/v21), 900 confirmation items (reproduces the pre-registration value).
- Held-out evaluation: TyDi E2b tool arm (runs_r2/tydi), 997 planned items; draft EM from the stored 'none' arm.
Simulated from stored traces; not a measured deployment.
Usage: python selective_activation_r2.py   -> out/selective_activation_r2.json
"""
import sys, json, hashlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
RB = HERE.parent / "rbo_v3"
sys.path.insert(0, str(RB))
import rbo_qa21 as Q  # pinned EM scorer and the KorQuAD validation bank

CODE = ("grounded", "short", "non_refusal")
SHARED = ("planner", "generator")


def tok(calls):
    miss = sum(1 for c in calls if c.get("prompt_tokens") is None)
    return sum((c.get("prompt_tokens") or 0) + (c.get("output_tokens") or 0) for c in calls), miss


def rows(p):
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]


def summarize(recs):
    n = len(recs)
    return {"n": n, "draft_acc": sum(r["d"] for r in recs) / n, "full_acc": sum(r["f"] for r in recs) / n,
            "selective_acc": sum(r["s"] for r in recs) / n, "items_skipped": sum(r["skip"] for r in recs),
            "skipped_and_full_differs": sum(1 for r in recs if r["skip"] and r["f"] != r["s"]),
            "tokens_full": sum(r["tf"] for r in recs) / n, "tokens_selective": sum(r["ts"] for r in recs) / n,
            "token_ratio": sum(r["ts"] for r in recs) / sum(r["tf"] for r in recs),
            "calls_missing_prompt_tokens": sum(r["miss"] for r in recs)}


def korquad():
    ids = [str(i) for i in json.loads((RB / "SPLIT_KORQUAD.json").read_text())["confirm"]]
    gold = {str(x["key"]): x["answers"] for x in Q.items()}
    R = {str(r["id"]): r for r in rows(RB / "runs_r2" / "v21" / "korquad_rbo21_qwen8-ax7-qwen8-qwen8.jsonl")}
    out = []
    for i in ids:
        r = R[i]
        dstep = r["trace"][0]
        assert dstep["step"] == "draft"
        d = float(Q.official_scores(dstep["answer"], gold[i])["em"])
        skip = all(dstep["check"][k] is True for k in CODE)
        tf, m = tok(r["calls"])
        ts, _ = tok([c for c in r["calls"] if c["role"] in SHARED])
        out.append({"d": d, "f": float(r["em"]), "s": d if skip else float(r["em"]), "skip": skip, "tf": tf,
                    "ts": ts if skip else tf, "miss": m})
    return summarize(out)


def tydi():
    p = RB / "runs_r2" / "tydi" / "e2b_qwen8-ax7-qwen8-qwen8.jsonl"
    R = rows(p)
    if len({str(r["id"]) for r in R}) != len(R):
        raise SystemExit("ABORT: duplicate ids")
    out = []
    for r in R:
        t = r["arms"]["tool"]
        dstep = t["trace"][0]
        assert dstep["step"] == "draft" and dstep["answer"] == r["draft"]
        d = float(r["arms"]["none"]["em"])
        skip = all(dstep["check"][k] is True for k in CODE)
        sh, m1 = tok(r["calls_shared"])
        ar, m2 = tok(t["calls"])
        out.append({"d": d, "f": float(t["em"]), "s": d if skip else float(t["em"]), "skip": skip, "tf": sh + ar,
                    "ts": sh if skip else sh + ar, "miss": m1 + m2})
    s = summarize(out)
    s["source_sha256"] = hashlib.sha256(p.read_bytes()).hexdigest()
    return s


def main():
    res = {"korquad_v21_main_manuscript_bank": korquad(), "tydi_e2b_tool_heldout": tydi()}
    (HERE / "out").mkdir(exist_ok=True)
    (HERE / "out" / "selective_activation_r2.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
