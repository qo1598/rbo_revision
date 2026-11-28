"""Pre-writing analyses from stored outputs only (2026-11-28; debate ruling turn5_sol_final_ruling.md, must-do (a)).
Descriptive unless stated. No model calls.
1. Cost curves: TyDi and KorQuAD self-consistency SC-1..15, IFEval-Ko best-of-1..10: accuracy, logged tokens/item and
   summed recorded call seconds/item (sequential call time, not end-to-end latency). RBO, single, Self-Refine (TyDi),
   Qwen3-14B and GPT-4o points where available.
2. TyDi and KorQuAD-train round-1 no-gate counterfactual from the E2b tool-arm traces (registered Section 2 item):
   accept the round-1 candidate vs the gated state after round 1.
3. QA unknown verdicts (typed parser) per bank and arm.
4. Table 6 (homogeneous assignment reruns): post hoc Holm over the eight homogeneous configurations.
Usage: python prewrite_analyses_r2.py -> out/prewrite_analyses_r2.json
"""
import json, sys
sys.argv = sys.argv[:1]
import confirmatory_r2 as C
from pathlib import Path

HERE = Path(__file__).resolve().parent
RUNS = C.RUNS
CFG = C.CFG


def secs(calls):
    return sum(float(c.get("seconds") or 0) for c in calls)


def holm(ps):
    order = sorted(range(len(ps)), key=lambda i: ps[i])
    adj, m, run = [0.0] * len(ps), len(ps), 0.0
    for r, i in enumerate(order):
        run = max(run, min(1.0, (m - r) * ps[i]))
        adj[i] = run
    return adj


def curves():
    out = {}
    # TyDi
    items = C.bank_items("tydi"); ids = sorted(items)
    E, SC = C.qa_arm("tydi", "e2b"), C.qa_arm("tydi", "sc")
    n = len(ids)
    out["tydi"] = {"n": n, "rbo_v21_tool": {
        "acc": sum(float(E[i]["arms"]["tool"]["em"]) for i in ids) / n,
        "tokens": sum(C.tokens(E[i]["calls_shared"]) + C.tokens(E[i]["arms"]["tool"]["calls"]) for i in ids) / n,
        "seconds": sum(secs(E[i]["calls_shared"]) + secs(E[i]["arms"]["tool"]["calls"]) for i in ids) / n},
        "sc": {}}
    for k in range(1, 16):
        out["tydi"]["sc"][k] = {"acc": sum(C.em_of(C.sc_answer(SC[i]["trace"][0]["answers"], k), items[i]) for i in ids) / n,
                                "tokens": sum(C.tokens(SC[i]["calls"][:k]) for i in ids) / n,
                                "seconds": sum(secs(SC[i]["calls"][:k]) for i in ids) / n}
    for name, f in (("single_ax7", "korquad_single21_ax7.jsonl"), ("single_qwen8", "korquad_single21_qwen8.jsonl"),
                    ("single_qwen14", "korquad_single21_qwen14.jsonl"), ("self_refine_ax7", "korquad_sr21_ax7.jsonl")):
        R = C.by_id(RUNS / "tydi" / f, ids, allow_extra=True)
        out["tydi"][name] = {"acc": sum(float(R[i]["em"]) for i in ids) / n,
                             "tokens": sum(C.tokens(R[i]["calls"]) for i in ids) / n,
                             "seconds": sum(secs(R[i]["calls"]) for i in ids) / n}
    G = C.by_id(RUNS / "tydi_gpt4o" / "korquad_gpt4o.jsonl", ids, allow_extra=True)
    out["tydi"]["gpt4o"] = {"acc": sum(float(G[i]["em"]) for i in ids) / n,
                            "tokens": sum((G[i]["usage"] or {}).get("total_tokens", 0) for i in ids) / n,
                            "seconds": None, "note": "API call; no timing recorded; tokens from API usage (GPT-4o tokenizer)"}
    # KorQuAD manuscript bank (900 confirm)
    kitems, sp = C.korquad_items(); test = sorted(sp["confirm"]); m = len(test)
    v21 = C.by_id(RUNS / "v21" / f"korquad_rbo21_{CFG}.jsonl", test, allow_extra=True)
    sc = C.by_id(RUNS / "v21" / "korquad_sc1521_ax7.jsonl", test, allow_extra=True)
    out["korquad"] = {"n": m, "rbo_v21": {"acc": sum(float(v21[i]["em"]) for i in test) / m,
                                          "tokens": sum(C.tokens(v21[i]["calls"]) for i in test) / m,
                                          "seconds": sum(secs(v21[i]["calls"]) for i in test) / m}, "sc": {}}
    for k in range(1, 16):
        out["korquad"]["sc"][k] = {"acc": sum(C.em_of(C.sc_answer(sc[i]["trace"][0]["answers"], k), kitems[i]) for i in test) / m,
                                   "tokens": sum(C.tokens(sc[i]["calls"][:k]) for i in test) / m,
                                   "seconds": sum(secs(sc[i]["calls"][:k]) for i in test) / m}
    # IFEval-Ko (292 confirm)
    ftest = sorted(C.ifeval_split()["confirm"]); q = len(ftest)
    r21 = C.by_id(RUNS / "v21" / f"ifeval_rbo21T2_{CFG}.jsonl", ftest, allow_extra=True)
    bt = C.by_id(RUNS / "bon" / "ifeval_bon_ax7-ax7.jsonl", ftest)
    out["ifeval"] = {"n": q, "rbo_v21": {"acc": sum(float(r21[i]["strict"]) for i in ftest) / q,
                                         "tokens": sum(C.tokens(r21[i]["calls"]) for i in ftest) / q,
                                         "seconds": sum(secs(r21[i]["calls"]) for i in ftest) / q}, "bon": {}}
    for N in range(1, 11):
        # planner call + first N generator samples (calls[0] is the planner)
        out["ifeval"]["bon"][N] = {"acc": sum(float(bt[i]["bon"][str(N)]["strict"]) for i in ftest) / q,
                                   "tokens": sum(bt[i]["bon"][str(N)]["tokens"] for i in ftest) / q,
                                   "seconds": sum(secs(bt[i]["calls"][:N + 1]) for i in ftest) / q}
    for name, f in (("single_ax7", "ifeval_single_ax7.jsonl"), ("single_qwen14", "ifeval_single_qwen14.jsonl")):
        R = C.by_id(RUNS / "v21" / f, ftest, allow_extra=True)
        out["ifeval"][name] = {"acc": sum(float(R[i]["strict"] in (True, "True", 1, 1.0)) for i in ftest) / q,
                               "tokens": sum(C.tokens(R[i]["calls"]) for i in ftest) / q if all("calls" in R[i] for i in ftest) else None,
                               "seconds": sum(secs(R[i]["calls"]) for i in ftest) / q if all("calls" in R[i] for i in ftest) else None}
    return out


def gate_round1(bank):
    items = C.bank_items(bank); ids = sorted(items)
    E = C.qa_arm(bank, "e2b")
    gated = acc_all = n_r1 = acc_cand = rej = 0
    for i in ids:
        tr = E[i]["arms"]["tool"]["trace"]
        draft = tr[0]["answer"]
        r1 = next((s for s in tr if s["step"] == "revise1"), None)
        g_ans = r1["answer"] if (r1 and r1.get("accepted") is True) else draft
        c_ans = r1["answer"] if r1 else draft
        gated += C.em_of(g_ans, items[i]); acc_all += C.em_of(c_ans, items[i])
        if r1:
            n_r1 += 1; rej += r1.get("accepted") is not True
    a = {i: 0 for i in ids}
    ga = {}; ca = {}
    for i in ids:
        tr = E[i]["arms"]["tool"]["trace"]; draft = tr[0]["answer"]
        r1 = next((s for s in tr if s["step"] == "revise1"), None)
        ga[i] = C.em_of(r1["answer"] if (r1 and r1.get("accepted") is True) else draft, items[i])
        ca[i] = C.em_of(r1["answer"] if r1 else draft, items[i])
    res = C.mcnemar(ga, ca)
    res.update(items_with_round1=n_r1, round1_candidates_rejected_by_gate=rej, label="post hoc descriptive: gated state after round 1 (a) vs accept-round-1 (b)")
    return res


def unknowns(bank):
    E = C.qa_arm(bank, "e2b")
    out = {}
    for arm in ("tool", "slm"):
        n = sum(1 for r in E.values() for s in r["arms"][arm]["trace"] if s["step"] in ("draft",) or s["step"].startswith("revise")
                for v in ([s.get("check", {}).get("llm")] if arm == "tool" else [s.get("llm")]) if v is None and
                (arm == "slm" or all(s.get("check", {}).get(k) is True for k in ("grounded", "short", "non_refusal"))))
        out[arm] = n
    return out


def table6_holm():
    d = json.loads((HERE / "out" / "section8_reruns.json").read_text(encoding="utf-8"))["table6"]
    homo = {c: e["v21_vs_single_same_env"] for c, e in d.items() if "v21_vs_single_same_env" in e}
    names = list(homo)
    adj = holm([homo[c]["p"] for c in names])
    return {c: {"diff_pt": 100 * homo[c]["diff"], "p": homo[c]["p"], "p_holm_posthoc": a} for c, a in zip(names, adj)}


def main():
    res = {"curves": curves(),
           "gate_round1_counterfactual": {b: gate_round1(b) for b in ("tydi", "kqtrain")},
           "qa_unknown_verdicts": {b: unknowns(b) for b in ("tydi", "kqtrain")},
           "table6_posthoc_holm": table6_holm()}
    (HERE / "out" / "prewrite_analyses_r2.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
    c = res["curves"]
    for b in ("tydi", "korquad"):
        print(b, "RBO", {k: round(v, 3) for k, v in (c[b].get("rbo_v21_tool") or c[b]["rbo_v21"]).items()})
        print("  SC", {k: (round(v["acc"], 3), round(v["tokens"]), round(v["seconds"], 1)) for k, v in c[b]["sc"].items() if k in (1, 3, 4, 5, 8, 15)})
    print("tydi refs", {k: {kk: (round(vv, 3) if isinstance(vv, float) else vv) for kk, vv in v.items() if kk != "note"} for k, v in c["tydi"].items() if k not in ("n", "sc", "rbo_v21_tool")})
    print("ifeval RBO", {k: round(v, 3) for k, v in c["ifeval"]["rbo_v21"].items()}, "BoN", {k: (round(v["acc"], 3), round(v["tokens"]), round(v["seconds"], 1)) for k, v in c["ifeval"]["bon"].items() if k in (1, 3, 5, 10)})
    print("ifeval refs", {k: c["ifeval"][k] for k in ("single_ax7", "single_qwen14")})
    for b, r in res["gate_round1_counterfactual"].items():
        print("gate r1", b, round(r["acc_a"], 4), round(r["acc_b"], 4), r["a_only"], r["b_only"], round(r["p"], 3), r["items_with_round1"], r["round1_candidates_rejected_by_gate"])
    print("unknowns", res["qa_unknown_verdicts"])
    print("table6", {k.split("-")[0]: (round(v["diff_pt"], 1), round(v["p"], 4), round(v["p_holm_posthoc"], 4)) for k, v in res["table6_posthoc_holm"].items()})


if __name__ == "__main__":
    main()
