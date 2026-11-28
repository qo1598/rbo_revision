"""R2 gate comparison (R7.3, R6.6, R9.3; 2026-11-26): gated v2.1 vs gate-off v2.1 from shared requests.

Per prompt, the gated controller (rbo21.run_item) runs first and the gate-off controller (rbo21_gateoff.run_item, built
by make_gateoff.py: every candidate accepted, round 2 still runs) second, on one r2_replay store. Plan, draft, checks
of the draft and the first repair candidate and its check are byte-identical requests, so both arms share them; the
arms diverge only after the first gate decision, and each then continues its own trajectory.
Usage (through run_r2.py): python run_r2.py r2_gate_arms SUBDIR SPLIT VARIANT P G C R [LIMIT]
"""
import sys, json
import rbo21 as V
import rbo21_gateoff as VG
import score_ifeval as S
from common import HERE, RUNS, journal
from r2_replay import Replay, annotate


def main():
    split, variant, P, G, C, R = sys.argv[1:7]
    limit = int(sys.argv[7]) if len(sys.argv) > 7 else 0  # smoke tests only (dev split)
    keys = json.loads((HERE / "SPLIT_IFEVAL.json").read_text())[split]
    keys = set(sorted(keys)[:limit] if limit else keys)
    name = f"gate_{variant}_{P}-{G}-{C}-{R}"
    done, add = journal(RUNS / f"ifeval_{name}.jsonl")
    real = (V.chat, VG.chat)
    for x in S.items():
        if x["key"] not in keys or x["key"] in done:
            continue
        rp = Replay()
        rec = {"id": x["key"], "arms": {}}
        V.chat = VG.chat = rp
        try:
            for arm, mod in (("gated", V), ("gate_off", VG)):
                rp.new_arm()
                answer, trace, calls = mod.run_item(x, variant, P, G, C, R)
                rec["arms"][arm] = {"text": answer, "trace": trace, "calls": annotate(calls, rp.log), **S.score(x, answer)}
        finally:
            V.chat, VG.chat = real
        if rec["arms"]["gated"]["trace"][1]["answer"] != rec["arms"]["gate_off"]["trace"][1]["answer"]:
            raise SystemExit("ABORT: drafts differ between arms")
        add(rec)
    print(name, len([k for k in keys if k in done]), "items written")


if __name__ == "__main__":
    main()
