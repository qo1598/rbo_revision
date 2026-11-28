"""R2 E2a' (IFEval-Ko, within-task verifiability, secondary): one plan + draft per item, three repair arms (2026-11-26;
revised after the pre-registration audit to use r2_replay).

All arms use the v2.1 IFEval controller (rbo21.run_item, unchanged) and differ only as follows:
  tool_ext   : variant T2 as registered for v2.1 (tool-measured requirements; Extender branch for "at least"
               word/sentence shortfalls, otherwise regenerate with REGEN).
  tool_noext : variant T2 with the Extender branch switched off (EXTENDABLE emptied), so every failure regenerates
               with the same REGEN prompt.
  slm        : variant L2 (every requirement judged by the Checker LLM; no tools, so no Extender; regenerate with REGEN).
Shared requests (r2_replay): the arms run in this order on one Replay store per item, so the Planner call, the
Generator draft and any other byte-identical request are made once and replayed (failures included). All three arms
therefore start from the same requirement list and draft by construction.
Usage (through run_r2.py): python run_r2.py r2_ifeval_arms SUBDIR SPLIT P G C R [LIMIT]
"""
import sys, json
import rbo21 as V
import score_ifeval as S
from common import HERE, RUNS, journal
from r2_replay import Replay, annotate

ARMS = (("tool_ext", "T2", True), ("tool_noext", "T2", False), ("slm", "L2", True))
_real_chat = V.chat
_ext = dict(V.EXTENDABLE)


def main():
    split, P, G, C, R = sys.argv[1:6]
    limit = int(sys.argv[6]) if len(sys.argv) > 6 else 0  # smoke tests only (dev split)
    keys = json.loads((HERE / "SPLIT_IFEVAL.json").read_text())[split]
    keys = set(sorted(keys)[:limit] if limit else keys)
    name = f"e2a_{P}-{G}-{C}-{R}"
    done, add = journal(RUNS / f"ifeval_{name}.jsonl")
    for x in S.items():
        if x["key"] not in keys or x["key"] in done:
            continue
        rp = Replay()
        rec = {"id": x["key"], "arms": {}}
        V.chat = rp
        try:
            for arm, variant, ext in ARMS:
                rp.new_arm()
                V.EXTENDABLE.clear()
                V.EXTENDABLE.update(_ext if ext else {})
                answer, trace, calls = V.run_item(x, variant, P, G, C, R)
                if "draft" not in rec:
                    rec["plan"], rec["draft"] = trace[0], trace[1]["answer"]
                elif trace[1]["answer"] != rec["draft"] or trace[0]["raw"] != rec["plan"]["raw"]:
                    raise SystemExit("ABORT: plan or draft differs between arms")
                rec["arms"][arm] = {"text": answer, "trace": trace[1:], "calls": annotate(calls, rp.log), **S.score(x, answer)}
        finally:
            V.chat = _real_chat
            V.EXTENDABLE.clear()
            V.EXTENDABLE.update(_ext)
        rec["draft_score"] = S.score(x, rec["draft"])
        add(rec)
    rows = [done[k] for k in keys if k in done]
    print(name, len(rows), "items written")  # no accuracy is printed during generation


if __name__ == "__main__":
    main()
