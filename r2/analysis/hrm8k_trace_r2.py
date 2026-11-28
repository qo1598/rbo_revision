"""HRM8K trace analysis (R7.2, R7.10), as fixed in PROTOCOL_R2_v2.md Section 8 (descriptive, labelled post hoc).
Input: the post-registration-reported trace rerun runs_r2/math_trace/hrm8k_rbo_qwen8-ax7-qwen8-qwen8.jsonl
(locked rbo_math.py with full call texts). Gold answers from the HRM8K GSM8K test file, used only for scoring.
Outputs: hrm8k_trace_r2.json (counts) and hrm8k_trace_cases_r2.md (one case per draft x final cell, lowest SHA-256 of id).
Usage: python hrm8k_trace_r2.py
"""
import sys, json, hashlib, collections
from pathlib import Path

HERE = Path(__file__).resolve().parent
RBO = HERE.parent / "rbo_v3"
sys.path.insert(0, str(RBO))
import rbo_math as M  # same parse/compare functions as the run

RUN = RBO / "runs_r2" / "math_trace" / "hrm8k_rbo_qwen8-ax7-qwen8-qwen8.jsonl"


def sha_id(i):
    return hashlib.sha256(str(i).encode()).hexdigest()


def main():
    gold = {str(x["key"]): x["gold"] for x in M.items()}
    if gold is None:
        raise SystemExit("ABORT: cannot load gold answers")
    rows = [json.loads(l) for l in RUN.read_text(encoding="utf-8").splitlines() if l.strip()]
    ids = [str(r["id"]) for r in rows]
    if len(set(ids)) != len(ids):
        raise SystemExit("ABORT: duplicate ids")
    out = {"source": RUN.name, "source_sha256": hashlib.sha256(RUN.read_bytes()).hexdigest(), "n_items": len(rows)}

    prog_cat = collections.Counter()
    prog_status = collections.Counter()
    cells = collections.defaultdict(list)
    changes = collections.Counter()
    r2w = []
    w2r = []
    for r in rows:
        g = gold[str(r["id"])]
        steps = {s["step"]: s for s in r["trace"]}
        draft = steps["draft"].get("answer")
        draft = None if draft is None else float(draft)
        prog = steps["program"]
        pv = prog.get("value")
        pv = None if pv is None else float(pv)
        has_checker = any(c["role"] == "checker" for c in r["calls"])
        if pv is None:
            cat = "no_value"
        else:
            cat = "matches_gold" if M.same(pv, g) else "differs_from_gold"
        prog_cat[cat] += 1
        prog_status[(cat, prog.get("status"))] += 1
        final = r["answer"]
        final = None if final is None else float(final)
        d_ok = draft is not None and M.same(draft, g)
        f_ok = bool(r["correct"])
        if f_ok != (final is not None and M.same(final, g)):
            raise SystemExit(f"ABORT: stored correctness disagrees with gold for item {r['id']}")
        cells[(d_ok, f_ok)].append(r)
        revs = [s for s in r["trace"] if s["step"].startswith("revise")]
        accepted = [s for s in revs if str(s.get("accepted")) == "True"]
        changed = final is not None and draft is not None and not M.same(final, draft) or (draft is None) != (final is None)
        if revs:
            changes[("revision_attempted", "accepted" if accepted else "rejected")] += 1
        if d_ok and not f_ok:
            adopted = bool(accepted) and pv is not None and final is not None and M.same(final, pv)
            r2w.append({"id": r["id"], "attributed_to_program": adopted, "program_category": cat})
        if (not d_ok) and f_ok:
            adopted = bool(accepted) and pv is not None and final is not None and M.same(final, pv)
            w2r.append({"id": r["id"], "via_program_value": adopted, "program_category": cat})
        r["_has_checker"] = has_checker
    n_prog = sum(r["_has_checker"] for r in rows)
    out["program_value_categories"] = {
        "denominator_items_with_program_call": n_prog, "denominator_all_items": len(rows),
        "counts": dict(prog_cat),
        "no_value_by_status": {s or "none": c for (cat, s), c in prog_status.items() if cat == "no_value"},
    }
    out["draft_final_cells"] = {f"draft_{'right' if a else 'wrong'}__final_{'right' if b else 'wrong'}": len(v)
                                for (a, b), v in sorted(cells.items())}
    out["accuracy"] = {"draft": sum(len(v) for (a, b), v in cells.items() if a) / len(rows),
                       "final": sum(len(v) for (a, b), v in cells.items() if b) / len(rows)}
    out["revisions"] = {f"{k[0]}_{k[1]}": v for k, v in changes.items()}
    out["right_to_wrong"] = {"n": len(r2w), "attributed_to_program": sum(x["attributed_to_program"] for x in r2w), "items": r2w}
    out["wrong_to_right"] = {"n": len(w2r), "via_program_value": sum(x["via_program_value"] for x in w2r), "items": w2r}
    (HERE / "hrm8k_trace_r2.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")

    md = ["# HRM8K trace cases (R7.2, R7.10)", "",
          f"Source: {RUN.name} (sha256 {out['source_sha256'][:12]}...). One case per draft x final cell: the item with the lowest SHA-256 of its id.", ""]
    for (a, b), v in sorted(cells.items()):
        r = min(v, key=lambda x: sha_id(x["id"]))
        md += [f"## draft {'right' if a else 'wrong'} -> final {'right' if b else 'wrong'} (n = {len(v)}; case id {r['id']}, gold {gold[str(r['id'])]:g})", ""]
        for s in r["trace"]:
            md.append(f"- trace: `{json.dumps(s, ensure_ascii=False)}`")
        for c in r["calls"]:
            md += ["", f"### {c['role']} ({c['model']})", "", "```", (c.get("text") or c.get("error") or "").strip(), "```"]
        md.append("")
    (HERE / "hrm8k_trace_cases_r2.md").write_text("\n".join(md), encoding="utf-8")
    print(json.dumps({k: v for k, v in out.items() if k not in ("right_to_wrong", "wrong_to_right")}, ensure_ascii=False, indent=1))
    print("right_to_wrong", out["right_to_wrong"]["n"], "attributed", out["right_to_wrong"]["attributed_to_program"],
          "| wrong_to_right", out["wrong_to_right"]["n"], "via program", out["wrong_to_right"]["via_program_value"])


if __name__ == "__main__":
    main()
