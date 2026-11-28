"""Summarize checker replay (R2 Q-W2): type of each `pass` value in the raw reply, whether bool() would differ from a
strict parse, and agreement of the replayed verdicts with the verdicts recorded in the original runs."""
import json, re, collections, glob, os
from pathlib import Path
D = Path(__file__).resolve().parent / "checker_replay"
H = Path(__file__).resolve().parents[1] / "rbo_v3"
conf = {"ifeval": set(json.loads((H / "SPLIT_IFEVAL.json").read_text())["confirm"]), "korquad": set(json.loads((H / "SPLIT_KORQUAD.json").read_text())["confirm"])}
def first_json(t):
    m = re.search(r"\{.*\}", t or "", re.S)
    return json.loads(m.group(0)) if m else None
out = {}
for f in sorted(D.glob("*.jsonl")):
    name = f.stem; task = name.split("_")[0]
    c = collections.Counter()
    for l in open(f, encoding="utf-8"):
        r = json.loads(l)
        if task in conf and r["id"] not in conf[task]: continue
        c["calls"] += 1
        try: j = first_json(r["raw"])
        except Exception: j = None
        if j is None: c["unparsable"] += 1; continue
        vals = [it.get("pass") for it in j.get("items", [])] if "items" in j else [j.get("pass")]
        if task != "korquad":
            try: vals = {int(it["n"]): it.get("pass") for it in j["items"]}
            except Exception: c["unparsable"] += 1; continue
        else:
            vals = {0: j.get("pass")}
        nonbool = [v for v in vals.values() if not isinstance(v, bool)]
        c["values"] += len(vals); c["nonbool_values"] += len(nonbool)
        c["calls_with_nonbool"] += bool(nonbool)
        c["string_false_like"] += sum(isinstance(v, str) and v.strip().lower() in ("false", "0", "no", "fail") for v in nonbool)
        for v in nonbool: c["nonbool_type_" + type(v).__name__] += 1
        rec = r.get("recorded")
        if task == "korquad":
            if rec is not None and isinstance(vals[0], bool): c["verdict_compared"] += 1; c["verdict_same"] += (vals[0] == rec)
        elif rec:
            for i in r["llm_idx"]:
                rv, nv = rec.get(str(i)), vals.get(i)
                if rv is None or not isinstance(nv, bool): continue
                c["verdict_compared"] += 1; c["verdict_same"] += (rv == nv)
    out[name] = dict(c)
print(json.dumps(out, indent=1))
json.dump(out, open(D.parent / "checker_replay_summary.json", "w"), indent=1)
