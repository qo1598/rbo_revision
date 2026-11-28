"""Section 8 of PROTOCOL_R2_v2.md: reruns, Table 6 and parser events (descriptive, unadjusted exact McNemar; post-review).
Confirmation items only (SPLIT_IFEVAL.json["confirm"], SPLIT_KORQUAD.json["confirm"]).
- v2.1 rerun vs v2 rerun, main configuration (IFEval-Ko, KorQuAD): "v2.1 bundle vs v2 in the pinned environment".
- v2 rerun vs the September (locked) result: "locked-to-rerun difference".
- Table 6: each v2.1 configuration vs its same-environment single baseline, locked v2 value for reference.
- Per v2.1 run: non-boolean verdicts, partial parses with a known failure, unknown verdicts in the re-check, items whose
  final output changed (v2.1 rerun vs the locked v2 output of the same configuration).
A difference is called material if p < .05 or |difference| >= 1.0 percentage point.
Usage: python section8_reruns_r2.py   -> out/section8_reruns.json
"""
import json, re
from pathlib import Path
from scipy.stats import binomtest

HERE = Path(__file__).resolve().parent
RB = HERE.parent / "rbo_v3"
LOCK, R2, REPRO = RB / "runs", RB / "runs_r2" / "v21", RB / "runs_r2" / "repro_v2"
IF_IDS = [str(i) for i in json.loads((RB / "SPLIT_IFEVAL.json").read_text())["confirm"]]
KQ_IDS = [str(i) for i in json.loads((RB / "SPLIT_KORQUAD.json").read_text())["confirm"]]
CONFIGS = ["qwen8-ax7-qwen8-qwen8", "midm2-ax7-midm2-hcx3", "midm2-midm2-midm2-midm2", "hcx3-hcx3-hcx3-hcx3",
           "exaone2-exaone2-exaone2-exaone2", "ax7-ax7-ax7-ax7", "exaone8-exaone8-exaone8-exaone8",
           "qwen8-qwen8-qwen8-qwen8", "qwen4-qwen4-qwen4-qwen4", "qwen1.7-qwen1.7-qwen1.7-qwen1.7"]


def load(p, ids):
    d = {}
    for l in p.read_text(encoding="utf-8").splitlines():
        if l.strip():
            r = json.loads(l)
            d[str(r["id"])] = r
    missing = [i for i in ids if i not in d]
    if missing:
        raise SystemExit(f"ABORT: {p.name} lacks {len(missing)} planned items")
    return {i: d[i] for i in ids}


def score(rows, key):
    return {i: float(r[key] in (True, "True", 1, 1.0)) if key == "strict" else float(r[key]) for i, r in rows.items()}


def mcn(a, b):
    ids = list(a)
    ao = sum(1 for i in ids if a[i] and not b[i])
    bo = sum(1 for i in ids if b[i] and not a[i])
    p = binomtest(ao, ao + bo, 0.5).pvalue if ao + bo else 1.0
    diff = (sum(a.values()) - sum(b.values())) / len(ids)
    return {"n": len(ids), "acc_a": sum(a.values()) / len(ids), "acc_b": sum(b.values()) / len(ids), "a_only": ao,
            "b_only": bo, "diff": diff, "p": float(p), "material": bool(p < 0.05 or abs(diff) >= 0.01)}


ITEM = re.compile(r'\{\s*"n"\s*:\s*(\d+)\s*,\s*"pass"\s*:\s*(true|false)\s*\}')


def parser_events(rows):
    """Re-parse every stored checker reply of a v2.1 IFEval-Ko run."""
    nonbool = partial_known_fail = replies = 0
    unknown_recheck = 0
    for r in rows.values():
        for t in r["trace"]:
            for raw in t.get("checker_raw") or []:
                replies += 1
                txt = raw if isinstance(raw, str) else json.dumps(raw)
                m = re.search(r"\{.*\}", txt or "", re.S)
                try:
                    j = json.loads(m.group(0)) if m else None
                except Exception:
                    j = None
                items = j.get("items") if isinstance(j, dict) else None
                if isinstance(items, list):
                    nonbool += sum(1 for it in items if isinstance(it, dict) and "pass" in it and not isinstance(it["pass"], bool))
                else:
                    rec = ITEM.findall(txt or "")
                    if any(p == "false" for _, p in rec):
                        partial_known_fail += 1
            if t["step"].startswith("revise") and isinstance(t.get("check"), dict):
                unknown_recheck += sum(1 for v in t["check"].values() if v is None)
    return {"checker_replies": replies, "non_boolean_verdicts": nonbool,
            "unparsable_replies_with_recovered_failure": partial_known_fail, "unknown_verdicts_in_recheck": unknown_recheck}


def main():
    out = {"ifeval_n": len(IF_IDS), "korquad_n": len(KQ_IDS)}
    # main configuration, IFEval-Ko (strict) and KorQuAD (EM)
    m = "qwen8-ax7-qwen8-qwen8"
    if21 = score(load(R2 / f"ifeval_rbo21T2_{m}.jsonl", IF_IDS), "strict")
    if2r = score(load(REPRO / f"ifeval_rboT2_{m}.jsonl", IF_IDS), "strict")
    if2l = score(load(LOCK / f"ifeval_rboT2_{m}.jsonl", IF_IDS), "strict")
    kq21 = score(load(R2 / f"korquad_rbo21_{m}.jsonl", KQ_IDS), "em")
    kq2r = score(load(REPRO / f"korquad_rbo_{m}.jsonl", KQ_IDS), "em")
    kq2l = score(load(LOCK / f"korquad_rbo_{m}.jsonl", KQ_IDS), "em")
    out["main"] = {"ifeval": {"v21_vs_v2_rerun": mcn(if21, if2r), "v2_rerun_vs_locked": mcn(if2r, if2l)},
                   "korquad": {"v21_vs_v2_rerun": mcn(kq21, kq2r), "v2_rerun_vs_locked": mcn(kq2r, kq2l)}}
    # Table 6 and parser events
    t6 = {}
    for c in CONFIGS:
        rows21 = load(R2 / f"ifeval_rbo21T2_{c}.jsonl", IF_IDS)
        locked = load(LOCK / f"ifeval_rboT2_{c}.jsonl", IF_IDS)
        e = {"parser_events": parser_events(rows21),
             "final_output_changed_vs_locked_v2": sum(1 for i in IF_IDS if rows21[i]["text"] != locked[i]["text"]),
             "locked_v2_acc": sum(score(locked, "strict").values()) / len(IF_IDS)}
        homog = len(set(c.split("-"))) == 1
        if homog:
            mdl = c.split("-")[0]
            sing = score(load(R2 / f"ifeval_single_{mdl}.jsonl", IF_IDS), "strict")
            lsing = score(load(LOCK / f"ifeval_single_{mdl}.jsonl", IF_IDS), "strict")
            e["v21_vs_single_same_env"] = mcn(score(rows21, "strict"), sing)
            e["locked_single_acc"] = sum(lsing.values()) / len(IF_IDS)
        else:
            sing = score(load(R2 / "ifeval_single_ax7.jsonl", IF_IDS), "strict")
            e["v21_vs_single_ax7_same_env"] = mcn(score(rows21, "strict"), sing)
        t6[c] = e
    out["table6"] = t6
    (HERE / "out").mkdir(exist_ok=True)
    (HERE / "out" / "section8_reruns.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    f = lambda r: f"{r['acc_a']:.3f} vs {r['acc_b']:.3f} ({r['a_only']}/{r['b_only']}, p={r['p']:.3g}{', material' if r['material'] else ''})"
    for task in ("ifeval", "korquad"):
        print(task, "v2.1 vs v2 rerun:", f(out["main"][task]["v21_vs_v2_rerun"]), "| v2 rerun vs locked:", f(out["main"][task]["v2_rerun_vs_locked"]))
    for c, e in t6.items():
        k = "v21_vs_single_same_env" if "v21_vs_single_same_env" in e else "v21_vs_single_ax7_same_env"
        print(f"{c:34s} {f(e[k])}  locked v2 {e['locked_v2_acc']:.3f}  changed {e['final_output_changed_vs_locked_v2']}  {e['parser_events']}")


if __name__ == "__main__":
    main()
