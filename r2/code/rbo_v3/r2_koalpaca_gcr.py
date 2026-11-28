"""R2 E4 cell G+CR (KoAlpaca 350, R7.6): check + revise without requirements shown to the drafting generator (2026-11-26).

The v2.1 controller (rbo21.run_item, variant T2, qwen8 planner/checker/reviser, A.X generator) runs unchanged except
that its draft is the stored G cell output (single A.X on the same request text, greedy; runs_r2/v21/
orig350_ext_v3single_ax7.jsonl, generated in the pinned environment). The G prompt is the raw request, i.e. exactly the
draft the RBO generator would write without the requirement list. The planner still runs, and its list is used by the
checker, the reviser's regeneration prompt and the extender (disclosed: requirements reach the model at revision time).
The draft is replayed, not regenerated, so G and G+CR share the draft by construction, as P+G and P+G+CR do.
Output: runs_r2/<subdir>/orig350_ext_v21gcr.jsonl (judge `ext:` format, fields row/text).
Usage (through run_r2.py): python run_r2.py r2_koalpaca_gcr SUBDIR [LIMIT]
"""
import sys, json
from pathlib import Path
import rbo21 as V
from common import RUNS, journal
from run_koalpaca import BANK, request

G_FILE = "orig350_ext_v3single_ax7.jsonl"
_real_chat = V.chat


def main():
    limit = int(sys.argv[1]) if len(sys.argv) > 1 else 0  # smoke tests only
    g_path = Path(RUNS) / G_FILE
    gcell = {}
    for l in g_path.read_text(encoding="utf-8").splitlines():
        r = json.loads(l)
        gcell[r["row"]] = r
    items = [json.loads(l) for l in BANK.read_text(encoding="utf-8").splitlines()]
    if limit:
        items = items[:limit]
    missing = [x["row"] for x in items if x["row"] not in gcell]
    if missing:
        raise SystemExit(f"ABORT: G cell missing {len(missing)} rows, e.g. {missing[:3]}")
    done, add = journal(Path(RUNS) / "orig350_ext_v21gcr.jsonl")
    for x in items:
        if x["row"] in done:
            continue
        p = request(x)
        n = {"i": 0}

        def chat(mkey, messages, **kw):
            i = n["i"]
            n["i"] += 1
            if i == 1:  # the draft call: must be the raw request (GEN patched below) to the generator model
                if mkey != "ax7" or messages[0]["content"] != p:
                    raise SystemExit("ABORT: draft call is not the raw request to A.X")
                g = gcell[x["row"]]
                if g.get("error"):
                    raise RuntimeError("stored G call failed")  # run_item turns this into "" as the stored G is ""
                return {"text": g["text"], "prompt_tokens": 0, "output_tokens": 0, "seconds": 0, "replayed": True}
            return _real_chat(mkey, messages, **kw)

        V.chat, gen = chat, V.GEN
        V.GEN = "{prompt}"  # requirements withheld from the drafting generator only; REGEN/EXTEND unchanged
        try:
            ans, trace, calls = V.run_item({"prompt": p, "key": x["row"]}, "T2", "qwen8", "ax7", "qwen8", "qwen8")
        finally:
            V.chat, V.GEN = _real_chat, gen
        if trace[1]["answer"] != gcell[x["row"]]["text"]:
            raise SystemExit("ABORT: draft differs from the stored G output")
        calls[1]["replayed_from_G"] = True
        add({"id": x["row"], "row": x["row"], "text": ans, "trace": trace, "calls": calls})
    print("v21gcr", len(done))


if __name__ == "__main__":
    main()
