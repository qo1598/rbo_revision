"""Matched QA trace cases for R7.2 (PROTOCOL_R2_v2.md Section 8; descriptive, post hoc labelled).
Same rule as hrm8k_trace_r2.py: one case per draft x final cell (draft right/wrong x final right/wrong), the item with the
lowest SHA-256 of its id. Source: the KorQuAD v2.1 main-configuration run (runs_r2/v21), 900 confirmation items, the QA
counterpart of the HRM8K main configuration. QA traces store plan, draft, checks, checker replies and candidates (no call
texts); question, passage and gold come from the bank and are used only for display and scoring.
Outputs: qa_trace_r2.json (cell counts, revision outcomes) and qa_trace_cases_r2.md.
Usage: python qa_trace_cases_r2.py
"""
import sys, json, hashlib, collections
from pathlib import Path

HERE = Path(__file__).resolve().parent
RB = HERE.parent / "rbo_v3"
sys.path.insert(0, str(RB))
import rbo_qa21 as Q

RUN = RB / "runs_r2" / "v21" / "korquad_rbo21_qwen8-ax7-qwen8-qwen8.jsonl"
sha_id = lambda i: hashlib.sha256(str(i).encode()).hexdigest()


def main():
    ids = [str(i) for i in json.loads((RB / "SPLIT_KORQUAD.json").read_text())["confirm"]]
    bank = {str(x["key"]): x for x in Q.items()}
    R = {str(r["id"]): r for r in (json.loads(l) for l in RUN.read_text(encoding="utf-8").splitlines() if l.strip())}
    missing = [i for i in ids if i not in R]
    if missing:
        raise SystemExit(f"ABORT: {len(missing)} planned items missing")
    cells = collections.defaultdict(list)
    rev = collections.Counter()
    flag = collections.Counter()
    for i in ids:
        r, x = R[i], bank[i]
        d = r["trace"][0]
        d_ok = Q.official_scores(d["answer"], x["answers"])["em"] == 1.0
        f_ok = float(r["em"]) == 1.0
        if f_ok != (Q.official_scores(r["answer"], x["answers"])["em"] == 1.0):
            raise SystemExit(f"ABORT: stored EM disagrees for {i}")
        cells[(d_ok, f_ok)].append(i)
        c = d["check"]
        flag[("draft_right" if d_ok else "draft_wrong", "code_fail" if not all(c[k] is True for k in ("grounded", "short", "non_refusal"))
              else ("slm_fail" if c["llm"] is False else ("slm_unknown" if c["llm"] is None else "all_pass")))] += 1
        revs = [s for s in r["trace"] if s["step"].startswith("revise")]
        if revs:
            mode = revs[0]["mode"]
            rev[(mode, "accepted" if any(s.get("accepted") is True for s in revs) else "rejected")] += 1
    out = {"source": RUN.name, "source_sha256": hashlib.sha256(RUN.read_bytes()).hexdigest(), "n_items": len(ids),
           "draft_final_cells": {f"draft_{'right' if a else 'wrong'}__final_{'right' if b else 'wrong'}": len(v)
                                 for (a, b), v in sorted(cells.items())},
           "draft_flags": {f"{a}__{b}": c for (a, b), c in sorted(flag.items())},
           "revisions_by_first_mode": {f"{m}_{s}": c for (m, s), c in sorted(rev.items())}}
    (HERE / "qa_trace_r2.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    md = ["# KorQuAD trace cases (R7.2), matched to the HRM8K cases", "",
          f"Source: {RUN.name} (sha256 {out['source_sha256'][:12]}...). One case per draft x final cell: the item with the lowest SHA-256 of its id.", ""]
    for (a, b), v in sorted(cells.items()):
        i = min(v, key=sha_id)
        x, r = bank[i], R[i]
        md += [f"## draft {'right' if a else 'wrong'} -> final {'right' if b else 'wrong'} (n = {len(v)}; case id {i})", "",
               f"- question: {x['question']}", f"- gold: {json.dumps(x['answers'], ensure_ascii=False)}",
               f"- passage: {x['context']}", ""]
        for s in r["trace"]:
            md.append(f"- trace: `{json.dumps(s, ensure_ascii=False)}`")
        md.append("")
    (HERE / "qa_trace_cases_r2.md").write_text("\n".join(md), encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
