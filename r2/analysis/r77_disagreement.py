"""R7.7 (descriptive): human-vs-LLM-panel disagreement on the 35 R1 pairs (RBO v2 vs single A.X, KoAlpaca), by length
ratio and by the reason categories raters marked. Uses the stored returns, mapping and panel labels; no model calls."""
import json, sys, collections
from pathlib import Path
REV = Path(__file__).resolve().parent.parent
HE = REV / "human_eval_2026_10"
sys.argv = [sys.argv[0], "--nine"]
sys.path.insert(0, str(HE))
import analyze as A

mapping = json.loads((HE / "private" / A.MAPFILE).read_text(encoding="utf-8"))
sample = json.loads((HE / "SAMPLE.json").read_text(encoding="utf-8"))
labels, _ = A.load_returns(HE / "returns", mapping)
rows = [x["row"] for x in sample if x["comp"] == "R1"]
pan = {json.loads(z)["row"]: json.loads(z)["panel"] for z in (A.S / A.PANEL["R1"]).read_text(encoding="utf-8").splitlines()}
txt = lambda f: {json.loads(l)["row"]: json.loads(l)["text"] for l in (A.S / f).read_text(encoding="utf-8").splitlines()}
rbo, single = txt("orig350_ext_rbov3.jsonl"), txt("orig350_ext_v3single_ax7.jsonl")
pmap = {"x": "A", "y": "B", "tie": "tie"}
out = []
for r in rows:
    votes = [labels[(p, "core", "R1", r)] for p in A.RATERS if (p, "core", "R1", r) in labels]
    cons = A.consensus([v["label"] for v in votes])
    pl = pmap.get(pan.get(r), "unresolved")
    ratio = len(rbo[r]) / max(1, len(single[r]))
    tags = collections.Counter(t for v in votes if v["label"] in ("A", "B") for t in v["tags"])
    out.append({"row": r, "human": cons, "panel": pl, "len_ratio_rbo_over_single": round(ratio, 3), "tags": dict(tags)})
both = [o for o in out if o["human"] in A.CATS3 and o["panel"] in A.CATS3]
agree = [o for o in both if o["human"] == o["panel"]]
dis = [o for o in both if o["human"] != o["panel"]]
def band(x):
    return "RBO shorter (<0.8)" if x < 0.8 else ("similar (0.8-1.25)" if x <= 1.25 else "RBO longer (>1.25)")
tab = collections.defaultdict(lambda: {"agree": 0, "disagree": 0})
for o in both:
    tab[band(o["len_ratio_rbo_over_single"])]["agree" if o in agree else "disagree"] += 1
dir_tab = collections.Counter((o["human"], o["panel"]) for o in dis)
tags_dis = collections.Counter(); [tags_dis.update(o["tags"]) for o in dis]
tags_agr = collections.Counter(); [tags_agr.update(o["tags"]) for o in agree]
res = {"pairs": len(out), "both_resolved": len(both), "agree": len(agree), "disagree": len(dis),
       "unresolved_human": sum(o["human"] == "unresolved" for o in out), "unresolved_panel": sum(o["panel"] == "unresolved" for o in out),
       "by_length_band": dict(tab), "disagreement_direction_human_panel": {f"{h}|{p}": n for (h, p), n in dir_tab.items()},
       "reason_tags_in_disagreements": dict(tags_dis), "reason_tags_in_agreements": dict(tags_agr),
       "note": "A = RBO v2, B = single A.X; descriptive, 35 pairs; no claim of judge bias"}
(Path(__file__).resolve().parent / "r77_disagreement.json").write_text(json.dumps({"summary": res, "pairs": out}, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps(res, ensure_ascii=False, indent=1))
