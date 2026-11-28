"""Frozen analysis for the R2 preregistration (2026-11-26). Builds every registered endpoint from the planned item
inventories and the run files; nothing here is tuned after outcomes.

Usage: python confirmatory_r2.py TASK [ARG]
  dryrun                 E1 code path on the 17 TyDi smoke items (file names/schemas only; prints no results)
  e1 tydi | e1 kqtrain   E1 H1-H4 (gatekeeping), sensitivities, P1 decomposition, descriptive references (tydi)
  e2b                    E2b P-b1, P-b2, P-b3 pooled over both fresh banks (bank-stratified bootstrap)
  calibrate              E3: write E3_CALIBRATION.json (k*, N*) from the disjoint calibration runs (before registration)
  e3                     E3: TyDi (confirmatory), IFEval-Ko BoN and KorQuAD SC (secondary, Holm over 2)
  e2a                    E2a' three contrasts (Holm over 3)
  gate                   gated vs gate-off v2.1 (RBO v1-model configuration)
  e5 [primary|gpt41|luna] E5 (primary = gpt41 unless a gpt41 configuration halt is recorded, then luna) b vs c (primary), d vs a and b vs a (Holm over 2), score-0 stratum
  e4 OUT_DIR [--drop-judge NAME]   E4 checking + interaction (Holm over 2), planning, overall, drift
Output: JSON on stdout and r2_analysis/out/<task>_<arg>.json.

Conventions (protocol Section 0)
- Each contrast reads only the arms it needs and requires exactly the planned item IDs; a duplicate, an unexpected ID
  or a missing item makes that contrast "not tested" (never analysed on a prefix). Holm uses the planned family size;
  an untested member enters with p = 1.
- Exact McNemar = exact two-sided binomial test on discordant items. Sign test = exact two-sided binomial test on nonzero
  item scores. Supported = rejection (Holm-adjusted where registered) in the predicted direction.
- Intervals are marginal: Clopper-Pearson for accuracies; paired differences by item bootstrap (10,000 resamples, seed
  20261126, percentile), stratified by bank when banks are pooled.
- Failure sensitivity: items with a failed call in either compared arm are excluded; shared calls count for both; SC-k
  uses only the calls of its first k samples.
"""
import sys, json, random
from pathlib import Path
from scipy.stats import binomtest

REV = Path(__file__).resolve().parent.parent
V3 = REV / "rbo_v3"
sys.path.insert(0, str(V3))
OUT = Path(__file__).resolve().parent / "out"
RUNS = V3 / "runs_r2"
CFG = "qwen8-ax7-qwen8-qwen8"
V1CFG = "midm2-ax7-midm2-hcx3"
BANKDIR = {"tydi": REV / "experiments/r2/qa_banks/tydi", "kqtrain": REV / "experiments/r2/qa_banks/korquad_train",
           "tydi_smoke": REV / "experiments/r2/qa_banks/tydi_smoke"}
BOOT, SEED = 10000, 20261126
SUB = {"tydi": "tydi", "kqtrain": "kqtrain"}


class NotTested(Exception):
    pass


# ---------- io and inventories ----------
def jl(p):
    return [json.loads(l) for l in Path(p).read_text(encoding="utf-8").splitlines() if l.strip()]


def by_id(p, planned, allow_extra=False):
    """Records keyed by id; exactly the planned ids (duplicates or unexpected ids abort the contrast)."""
    p = Path(p)
    if not p.exists():
        raise NotTested(f"missing file {p.name}")
    out = {}
    for r in jl(p):
        if r["id"] in out:
            raise NotTested(f"duplicate id {r['id']} in {p.name}")
        out[r["id"]] = r
    extra = set(out) - set(planned)
    if extra and not allow_extra:
        raise NotTested(f"{p.name}: {len(extra)} unexpected ids")
    sel = {i: out[i] for i in planned if i in out}
    if len(sel) != len(planned):
        raise NotTested(f"{p.name}: {len(planned) - len(sel)} planned items absent")
    return sel


def bank_items(bank):
    return {i: json.loads(l) for i, l in enumerate((BANKDIR[bank] / "bank.jsonl").read_text(encoding="utf-8").splitlines())}


def korquad_items():
    import rbo_qa21 as Q
    return {x["key"]: x for x in Q.items()}, json.loads((V3 / "SPLIT_KORQUAD.json").read_text())


def ifeval_split():
    return json.loads((V3 / "SPLIT_IFEVAL.json").read_text())


def em_of(answer, item):
    from rbo_qa21 import official_scores
    return float(official_scores(answer, item["answers"])["em"])


def failed(calls):
    return any("error" in c for c in calls or [])


def tokens(calls):
    return sum((c.get("prompt_tokens") or 0) + (c.get("output_tokens") or 0) for c in calls or [])


def missing_token_fields(calls):
    return sum((c.get("prompt_tokens") is None) + (c.get("output_tokens") is None) for c in calls or [])


# ---------- statistics ----------
def cp(k, n):
    if n == 0:
        return [None, None]
    ci = binomtest(k, n).proportion_ci(0.95, method="exact")
    return [float(ci.low), float(ci.high)]


def boot_diff(a, b, strata=None):
    ids = sorted(a)
    groups = {}
    for i in ids:
        groups.setdefault(strata(i) if strata else 0, []).append(i)
    rng = random.Random(SEED)
    ds = []
    for _ in range(BOOT):
        s = n = 0
        for g in groups.values():
            for _ in range(len(g)):
                i = g[rng.randrange(len(g))]
                s += a[i] - b[i]
                n += 1
        ds.append(s / n)
    ds.sort()
    return [ds[int(0.025 * BOOT)], ds[int(0.975 * BOOT) - 1]]


def mcnemar(a, b, strata=None, ci=True):
    ids = sorted(a)
    if set(ids) != set(b):
        raise NotTested("arms cover different items")
    n10 = sum(1 for i in ids if a[i] and not b[i])
    n01 = sum(1 for i in ids if b[i] and not a[i])
    p = float(binomtest(n10, n10 + n01, 0.5).pvalue) if n10 + n01 else 1.0
    ka, kb = int(sum(a.values())), int(sum(b.values()))
    r = {"n": len(ids), "acc_a": ka / len(ids), "acc_a_ci": cp(ka, len(ids)), "acc_b": kb / len(ids),
         "acc_b_ci": cp(kb, len(ids)), "a_only": n10, "b_only": n01, "diff": (n10 - n01) / len(ids), "p": p}
    if ci:
        r["diff_ci_bootstrap"] = boot_diff(a, b, strata)
    return r


def sign(scores):
    pos = sum(1 for s in scores if s > 0)
    neg = sum(1 for s in scores if s < 0)
    p = float(binomtest(pos, pos + neg, 0.5).pvalue) if pos + neg else 1.0
    return {"positive": pos, "negative": neg, "zero": sum(1 for s in scores if s == 0), "p": p,
            "positive_share_ci": cp(pos, pos + neg)}


def holm(ps):
    ps = [1.0 if p is None else p for p in ps]
    order = sorted(range(len(ps)), key=lambda i: ps[i])
    adj, run = [0.0] * len(ps), 0.0
    for r, i in enumerate(order):
        run = max(run, min(1.0, (len(ps) - r) * ps[i]))
        adj[i] = run
    return adj


def family(named, direction=+1):
    """named: list of (name, thunk returning a mcnemar/sign result with 'p' and 'diff' or 'positive/negative')."""
    res = {}
    for name, fn in named:
        try:
            res[name] = fn()
        except NotTested as e:
            res[name] = {"status": f"not tested: {e}"}
    adj = holm([res[n].get("p") for n, _ in named])
    for (n, _), q in zip(named, adj):
        if "p" not in res[n]:
            continue
        eff = res[n]["diff"] if "diff" in res[n] else res[n]["positive"] - res[n]["negative"]
        res[n].update(p_holm=q, outcome=("favourable rejection" if q < 0.05 and eff * direction > 0 else
                                         "unfavourable rejection" if q < 0.05 else "nonrejection"))
    return res


def sc_answer(answers, k):
    if len(answers) < k:
        raise NotTested(f"SC record has {len(answers)} samples, {k} required")
    from rbo_qa21 import normalize  # the runner's vote: plurality among nonempty normalised answers, ties -> earliest
    votes = {}
    for a in answers[:k]:
        if a:
            key = normalize(a).replace(" ", "")
            votes[key] = votes.get(key, 0) + 1
    if not votes:
        return ""
    top = max(votes.values())
    return next(a for a in answers[:k] if a and votes[normalize(a).replace(" ", "")] == top)


# ---------- E1 ----------
def qa_arm(bank, arm):
    d = RUNS / SUB[bank]
    ids = sorted(bank_items(bank))
    f = {"e2b": f"e2b_{CFG}.jsonl", "v2": f"korquad_rbo_{CFG}.jsonl", "single": "korquad_single21_ax7.jsonl",
         "sc": "korquad_sc1521_ax7.jsonl" if bank == "tydi" else "korquad_sc321_ax7.jsonl",
         "qwen8": "korquad_single21_qwen8.jsonl", "qwen14": "korquad_single21_qwen14.jsonl", "sr": "korquad_sr21_ax7.jsonl",
         "gpt4o": "korquad_gpt4o.jsonl"}[arm]
    if arm == "gpt4o":
        d = RUNS / "tydi_gpt4o"
    return by_id(d / f, ids)


def e1(bank):
    items = bank_items(bank)
    ids = sorted(items)
    cache = {}

    def arm(name):
        if name not in cache:
            cache[name] = qa_arm(bank, name)
        return cache[name]
    em = lambda name: {i: float(arm(name)[i]["em"]) for i in ids}
    v21 = lambda: {i: float(arm("e2b")[i]["arms"]["tool"]["em"]) for i in ids}
    sc3 = lambda: {i: em_of(sc_answer(arm("sc")[i]["trace"][0]["answers"], 3), items[i]) for i in ids}
    out = {"bank": bank, "n_planned": len(ids)}
    st1 = family([("H1_v2_vs_single", lambda: mcnemar(em("v2"), em("single"))),
                  ("H2_v2_vs_sc3", lambda: mcnemar(em("v2"), sc3()))])
    out.update(st1)
    if all(st1[n].get("outcome") == "favourable rejection" for n in st1):
        out.update(family([("H3_v21_vs_single", lambda: mcnemar(v21(), em("single"))),
                           ("H4_v21_vs_sc3", lambda: mcnemar(v21(), sc3()))]))
    else:
        out["H3_H4"] = "not tested (stage-1 gate: H1 and H2 must both reject favourably)"
    # sensitivities (unadjusted)
    sub = lambda d, ex: {i: v for i, v in d.items() if i not in ex}
    long_ids = {i for i in ids if not any(len(a) <= 40 for a in items[i]["answers"])}
    for test, other in (("H1", "single"), ("H2", "sc")):
        try:
            V2 = em("v2")
            B = em("single") if other == "single" else sc3()
            calls_b = (lambda i: arm("single")[i]["calls"]) if other == "single" else (lambda i: arm("sc")[i]["calls"][:3])
            trunc = {i for i in ids if any((c.get("prompt_tokens") or 0) >= 8000 for c in arm("single")[i]["calls"])}  # registered rule: the single A.X call
            fail = {i for i in ids if failed(arm("v2")[i]["calls"]) or failed(calls_b(i))}
            out[f"sens_{test}"] = {tag: {"excluded": len(ex), "result": mcnemar(sub(V2, ex), sub(B, ex), ci=False)}
                                   for tag, ex in (("without_long_answer_items", long_ids), ("without_prompt_ge_8000", trunc),
                                                   ("without_failed_calls", fail))}
        except NotTested as e:
            out[f"sens_{test}"] = f"not computed: {e}"
    try:
        out["identity_single_vs_sc_sample0"] = sum(arm("single")[i]["answer"] == arm("sc")[i]["trace"][0]["answers"][0] for i in ids) / len(ids)
    except NotTested as e:
        out["identity_single_vs_sc_sample0"] = f"not computed: {e}"
    # P1 decomposition
    for name in ("v2", "v21"):
        try:
            S = em("single")
            if name == "v2":
                D = {i: em_of(next(t["answer"] for t in arm("v2")[i]["trace"] if t.get("step") == "draft"), items[i]) for i in ids}
                F = em("v2")
            else:
                D = {i: float(arm("e2b")[i]["arms"]["none"]["em"]) for i in ids}
                F = v21()
            fx = sum(1 for i in ids if F[i] and not D[i]); hm = sum(1 for i in ids if D[i] and not F[i])
            out[f"P1_{name}"] = {"final_minus_single": (sum(F.values()) - sum(S.values())) / len(ids),
                                 "draft_minus_single": (sum(D.values()) - sum(S.values())) / len(ids),
                                 "repair_term": (fx - hm) / len(ids), "fixes": fx, "harms": hm}
        except NotTested as e:
            out[f"P1_{name}"] = f"not computed: {e}"
    try:
        out["identity_v2_vs_v21_final"] = sum(arm("v2")[i]["answer"] == arm("e2b")[i]["arms"]["tool"]["answer"] for i in ids) / len(ids)
        out["v21_vs_v2"] = mcnemar(v21(), em("v2"), ci=False)
    except NotTested as e:
        out["v21_vs_v2"] = f"not computed: {e}"
    if bank == "tydi":
        for ref in ("qwen8", "qwen14", "sr", "gpt4o"):
            try:
                out[f"ref_{ref}_vs_v2"] = mcnemar(em(ref), em("v2"), ci=False)
                out[f"ref_{ref}_tokens_per_item"] = sum(tokens(arm(ref)[i].get("calls")) for i in ids) / len(ids) if ref != "gpt4o" else None
            except (NotTested, KeyError) as e:
                out[f"ref_{ref}_vs_v2"] = f"not computed: {e}"
    return out


# ---------- E2b ----------
def e2b():
    T, Sl, D, F = {}, {}, {}, []
    for bank in ("tydi", "kqtrain"):
        try:
            arm = qa_arm(bank, "e2b")
        except NotTested as e:
            return {"status": f"not tested: {bank} {e}"}
        for i, r in arm.items():
            k = (bank, i)
            T[k], Sl[k], D[k] = float(r["arms"]["tool"]["em"]), float(r["arms"]["slm"]["em"]), float(r["arms"]["none"]["em"])
            tc = r["arms"]["tool"]["trace"][0]["check"]
            v = r["arms"]["slm"]["trace"][0]["llm"]
            F.append({"k": k, "code_flag": not all(tc[c] for c in ("grounded", "short", "non_refusal")),
                      "slm_flag": v is False, "slm_unknown": v is None, "wrong": not D[k],
                      "failed_tool": failed(r["calls_shared"]) or failed(r["arms"]["tool"]["calls"]),
                      "failed_slm": failed(r["calls_shared"]) or failed(r["arms"]["slm"]["calls"])})
    st = lambda k: k[0]
    out = {"per_bank": {}}
    for bank in ("tydi", "kqtrain"):
        f = lambda d: {k: v for k, v in d.items() if k[0] == bank}
        out["per_bank"][bank] = {"P-b2": mcnemar(f(T), f(D), ci=False), "P-b3": mcnemar(f(T), f(Sl), ci=False),
                                 "slm_repair": mcnemar(f(Sl), f(D), ci=False)}
    out["pooled"] = family([("P-b2_tool_vs_draft", lambda: mcnemar(T, D, st)), ("P-b3_tool_vs_slm", lambda: mcnemar(T, Sl, st))])
    out["pooled"]["slm_repair_vs_draft"] = mcnemar(Sl, D, st)
    cc = {f["k"]: float(f["code_flag"] == f["wrong"]) for f in F}
    sc = {f["k"]: float(f["slm_flag"] == f["wrong"]) for f in F}
    pb1 = mcnemar(cc, sc, st)

    def conf(flag):
        m = {"tp": sum(1 for f in F if f[flag] and f["wrong"]), "fp": sum(1 for f in F if f[flag] and not f["wrong"]),
             "fn": sum(1 for f in F if not f[flag] and f["wrong"]), "tn": sum(1 for f in F if not f[flag] and not f["wrong"])}
        m["precision"], m["precision_ci"] = (m["tp"] / (m["tp"] + m["fp"]) if m["tp"] + m["fp"] else None), cp(m["tp"], m["tp"] + m["fp"])
        m["recall"], m["recall_ci"] = (m["tp"] / (m["tp"] + m["fn"]) if m["tp"] + m["fn"] else None), cp(m["tp"], m["tp"] + m["fn"])
        return m
    for bank in ("tydi", "kqtrain"):
        Fb = [f for f in F if f["k"][0] == bank]
        out["per_bank"][bank]["P-b1"] = mcnemar({f["k"]: float(f["code_flag"] == f["wrong"]) for f in Fb},
                                                {f["k"]: float(f["slm_flag"] == f["wrong"]) for f in Fb}, ci=False)
    pb1.update({"code": conf("code_flag"), "slm": conf("slm_flag"), "slm_unknown": sum(f["slm_unknown"] for f in F),
                "outcome": ("code classifier more often correct" if pb1["p"] < 0.05 and pb1["diff"] > 0 else
                            "sLM classifier more often correct" if pb1["p"] < 0.05 else "no detectable difference")})
    out["pooled"]["P-b1"] = pb1
    ex2 = {f["k"] for f in F if f["failed_tool"]}
    ex3 = {f["k"] for f in F if f["failed_tool"] or f["failed_slm"]}
    sub = lambda d, ex: {k: v for k, v in d.items() if k not in ex}
    out["sens_without_failed_calls"] = {"P-b2": {"excluded": len(ex2), "result": mcnemar(sub(T, ex2), sub(D, ex2), ci=False)},
                                        "P-b3": {"excluded": len(ex3), "result": mcnemar(sub(T, ex3), sub(Sl, ex3), ci=False)}}
    return out


# ---------- E3 ----------
def first_at_least(costs, target, kmax):
    k = next((k for k in range(1, kmax + 1) if costs[k] >= target), kmax)
    return k


def label_ratio(r):
    if r is None:
        return "ratio undefined"
    return "under budget" if r < 1.0 else ("at matched logged-token budget" if r <= 1.25 else f"comparator with {r:.2f} times the logged-token budget")


CAL = Path(__file__).resolve().parent / "E3_CALIBRATION.json"


def sha_file(p):
    import hashlib
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def calibrate():
    """Run once before registration: fixes k*/N* from token logs of the disjoint calibration items and records the
    calibration item IDs and journal hashes. Reads no correctness field."""
    out = {}
    cal_ids = sorted(bank_items("tydi_smoke"))
    fe, fs = RUNS / "dryrun_tydi" / f"e2b_{CFG}.jsonl", RUNS / "dryrun_tydi" / "korquad_sc1521_ax7.jsonl"
    ce, cs = by_id(fe, cal_ids), by_id(fs, cal_ids)
    rbo = sum(tokens(ce[i]["calls_shared"]) + tokens(ce[i]["arms"]["tool"]["calls"]) for i in cal_ids) / len(cal_ids)
    sc = {k: sum(tokens(cs[i]["calls"][:k]) for i in cal_ids) / len(cal_ids) for k in range(1, 16)}
    out["tydi"] = {"k_star": first_at_least(sc, rbo, 15), "ids": cal_ids, "rbo_tokens": rbo, "sc_tokens": sc,
                   "missing_token_fields": sum(missing_token_fields(ce[i]["calls_shared"]) + missing_token_fields(ce[i]["arms"]["tool"]["calls"])
                                               + missing_token_fields(cs[i]["calls"]) for i in cal_ids),
                   "journals": {fe.name: sha_file(fe), fs.name: sha_file(fs)}}
    sp = ifeval_split()
    cal = sorted(sp["dev"])[:10]
    fv, fb = RUNS / "v21" / f"ifeval_rbo21T2_{CFG}.jsonl", RUNS / "bon_cal" / "ifeval_bon_ax7-ax7.jsonl"
    v21, bc = by_id(fv, cal, allow_extra=True), by_id(fb, cal)
    rbo = sum(tokens(v21[i]["calls"]) for i in cal) / len(cal)
    bon = {N: sum(bc[i]["bon"][str(N)]["tokens"] for i in cal) / len(cal) for N in range(1, 11)}
    out["ifeval"] = {"n_star": first_at_least(bon, rbo, 10), "ids": cal, "rbo_tokens": rbo, "bon_tokens": bon,
                     "missing_token_fields": sum(missing_token_fields(v21[i]["calls"]) for i in cal)
                     + sum(missing_token_fields(bc[i]["calls"]) for i in cal),
                     "journals": {fb.name: sha_file(fb), fv.name: sha_file(fv)}}
    _, spk = korquad_items()
    calk = sorted(spk["dev"])
    fr, fk = RUNS / "v21" / f"korquad_rbo21_{CFG}.jsonl", RUNS / "v21" / "korquad_sc1521_ax7.jsonl"
    v21k, sck = by_id(fr, calk, allow_extra=True), by_id(fk, calk, allow_extra=True)
    rbo = sum(tokens(v21k[i]["calls"]) for i in calk) / len(calk)
    sc = {k: sum(tokens(sck[i]["calls"][:k]) for i in calk) / len(calk) for k in range(1, 16)}
    out["korquad"] = {"k_star": first_at_least(sc, rbo, 15), "ids": calk, "rbo_tokens": rbo, "sc_tokens": sc,
                      "missing_token_fields": sum(missing_token_fields(v21k[i]["calls"]) + missing_token_fields(sck[i]["calls"]) for i in calk),
                      "journals": {fr.name: sha_file(fr), fk.name: sha_file(fk)}}
    CAL.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
    return {k: {kk: v[kk] for kk in v if kk in ("k_star", "n_star")} for k, v in out.items()}


def e3():
    if not CAL.exists():
        return {"status": "not tested: E3_CALIBRATION.json (frozen before registration) is missing"}
    C = json.loads(CAL.read_text(encoding="utf-8"))
    out = {"calibration_sha256": sha_file(CAL)}

    def ratio(a, b):
        return (a / b) if b else None

    def tydi():
        k = C["tydi"]["k_star"]
        items = bank_items("tydi")
        ids = sorted(items)
        E, SC = qa_arm("tydi", "e2b"), qa_arm("tydi", "sc")
        rbo_tok = sum(tokens(E[i]["calls_shared"]) + tokens(E[i]["arms"]["tool"]["calls"]) for i in ids) / len(ids)
        sc_tok = sum(tokens(SC[i]["calls"][:k]) for i in ids) / len(ids)
        res = mcnemar({i: float(E[i]["arms"]["tool"]["em"]) for i in ids},
                      {i: em_of(sc_answer(SC[i]["trace"][0]["answers"], k), items[i]) for i in ids})
        r = ratio(sc_tok, rbo_tok)
        res.update(k_star=k, realised_ratio=r, budget_label=label_ratio(r),
                   missing_token_fields=sum(missing_token_fields(E[i]["calls_shared"]) + missing_token_fields(E[i]["arms"]["tool"]["calls"])
                                            + missing_token_fields(SC[i]["calls"][:k]) for i in ids))
        return res
    out.update(family([("tydi_v21_vs_sc_kstar", tydi)]))

    def ifeval():
        n = C["ifeval"]["n_star"]
        test = sorted(ifeval_split()["confirm"])
        v21 = by_id(RUNS / "v21" / f"ifeval_rbo21T2_{CFG}.jsonl", test, allow_extra=True)
        bt = by_id(RUNS / "bon" / "ifeval_bon_ax7-ax7.jsonl", test)
        r = ratio(sum(bt[i]["bon"][str(n)]["tokens"] for i in test) / len(test), sum(tokens(v21[i]["calls"]) for i in test) / len(test))
        res = mcnemar({i: float(v21[i]["strict"]) for i in test}, {i: float(bt[i]["bon"][str(n)]["strict"]) for i in test})
        res.update(n_star=n, realised_ratio=r, budget_label=label_ratio(r))
        return res

    def korquad():
        k = C["korquad"]["k_star"]
        items, sp = korquad_items()
        test = sorted(sp["confirm"])
        v21 = by_id(RUNS / "v21" / f"korquad_rbo21_{CFG}.jsonl", test, allow_extra=True)
        sc = by_id(RUNS / "v21" / "korquad_sc1521_ax7.jsonl", test, allow_extra=True)
        r = ratio(sum(tokens(sc[i]["calls"][:k]) for i in test) / len(test), sum(tokens(v21[i]["calls"]) for i in test) / len(test))
        res = mcnemar({i: float(v21[i]["em"]) for i in test}, {i: em_of(sc_answer(sc[i]["trace"][0]["answers"], k), items[i]) for i in test})
        res.update(k_star=k, realised_ratio=r, budget_label=label_ratio(r))
        return res
    out["secondary"] = family([("ifeval_v21_vs_bon_nstar", ifeval), ("korquad_v21_vs_sc_kstar", korquad)])
    return out


# ---------- E2a' and gate ----------
def e2a():
    test = sorted(ifeval_split()["confirm"])
    try:
        R = by_id(RUNS / "e2a" / f"ifeval_e2a_{CFG}.jsonl", test)
    except NotTested as e:
        return {"status": f"not tested: {e}"}
    s = lambda arm: {i: float(R[i]["arms"][arm]["strict"]) for i in test}
    out = family([("tool_ext_vs_slm", lambda: mcnemar(s("tool_ext"), s("slm"))), ("tool_noext_vs_slm", lambda: mcnemar(s("tool_noext"), s("slm"))),
                  ("tool_ext_vs_tool_noext", lambda: mcnemar(s("tool_ext"), s("tool_noext")))])
    out["draft_strict"] = sum(float(R[i]["draft_score"]["strict"]) for i in test) / len(test)
    return out


def gate():
    test = sorted(ifeval_split()["confirm"])
    try:
        R = by_id(RUNS / "gate" / f"ifeval_gate_T2_{V1CFG}.jsonl", test)
    except NotTested as e:
        return {"status": f"not tested: {e}"}
    g = {i: float(R[i]["arms"]["gated"]["strict"]) for i in test}
    o = {i: float(R[i]["arms"]["gate_off"]["strict"]) for i in test}
    res = mcnemar(o, g)
    acc = lambda arm: sum(1 for i in test for t in R[i]["arms"][arm]["trace"] if t.get("accepted") is True)
    rej = sum(1 for i in test for t in R[i]["arms"]["gate_off"]["trace"] if t.get("gate_would_accept") is False)
    res.update(accepted_revisions_gated=acc("gated"), accepted_revisions_gate_off=acc("gate_off"),
               gate_off_rounds_the_gate_would_have_rejected=rej,
               claim=("gate benefit in this configuration" if res["p"] < 0.05 and res["diff"] < 0 else "no gate benefit detected"))
    return res


# ---------- E5 ----------
E5_COMPS = (("b_vs_c", "b", "c", (1701, 1702, 1703)), ("d_vs_a", "d", "a", (1701,)), ("b_vs_a", "b", "a", (1701,)))
E5_ROOT = REV / "experiments" / "r2" / "e5"


def e5_primary_judge():
    """gpt41 unless its ledger records a configuration halt or its final pass is incomplete; then luna (never mixed)."""
    raw = E5_ROOT / "judging" / "gpt41" / "raw_events.jsonl"
    if raw.exists() and any(r.get("event") == "configuration_halt" for r in jl(raw)):
        return "luna", "gpt41 configuration halt recorded"
    return "gpt41", "no gpt41 halt recorded"


def e5(judge="primary"):
    reason = None
    if judge == "primary":
        judge, reason = e5_primary_judge()
    manifest = json.loads((REV / "experiments/v1/primary_item_manifest.json").read_text(encoding="utf-8"))["items"]
    items = {int(x["id"]): x for x in manifest}
    arms = {}
    for a in "abcd":
        p = E5_ROOT / a / "pipeline_results.jsonl"
        arms[a] = {}
        if p.exists():
            for r in jl(p):
                k = (int(r["seed"]), int(r["item_id"]))
                if k in arms[a]:
                    return {"status": f"not tested: duplicate pipeline record {a} {k}"}
                arms[a][k] = r
    vp = E5_ROOT / "judging" / judge / "verdicts.jsonl"
    V = jl(vp) if vp.exists() else []
    by_pair = {}
    for v in V:
        by_pair.setdefault(v["pair_id"], []).append(v)
    # Change 3 (2026-11-28): an order whose target used both registered attempts without a valid response is a missing
    # order, which the registered pair rule treats as unresolved (never a tie), not as an unattempted pair.
    # Balance refusals are not attempts (Change 2).
    rp = E5_ROOT / "judging" / judge / "raw_events.jsonl"
    spent = {}
    for r in (jl(rp) if rp.exists() else []):
        if r.get("ok") is False and "insufficient_quota" not in str(r.get("error", "")):
            spent[r["target_id"]] = spent.get(r["target_id"], 0) + 1
    out = {"judge": judge, "judge_selection": reason}
    for comp, xa, ya, seeds in E5_COMPS:
        cats = {"resolved": 0, "tie": 0, "identical": 0, "unresolved": 0, "missing_output": 0, "unattempted": 0}
        per_item = {}
        for i in items:
            vals = []
            for s in seeds:
                X, Y = arms[xa].get((s, i)), arms[ya].get((s, i))
                if X is None or Y is None:
                    cats["unattempted"] += 1; vals.append("absent"); continue  # arm not generated: contrast not tested
                if X.get("status") != "ok" or Y.get("status") != "ok" or X.get("final") is None or Y.get("final") is None:
                    cats["missing_output"] += 1; vals.append("missing"); continue  # terminal failure: never imputed
                if X["final"] == Y["final"]:
                    cats["identical"] += 1; vals.append(0); continue
                vs = {v["order"]: v for v in by_pair.get(f"{comp}-s{s}-i{i}", []) if v["order"] in ("base", "reciprocal")}
                if len(vs) < 2:
                    pid = f"{comp}-s{s}-i{i}"
                    if all(o in vs or spent.get(f"{pid}-{o}", 0) >= 2 for o in ("base", "reciprocal")):
                        cats["unresolved"] += 1; cats["unresolved_attempts_exhausted"] = cats.get("unresolved_attempts_exhausted", 0) + 1
                        vals.append(None); continue
                    cats["unattempted"] += 1; vals.append("absent"); continue
                m1, m2 = vs["base"]["mapped"], vs["reciprocal"]["mapped"]
                if m1 == m2 and m1 != "unable":
                    v = {"x": 1, "y": -1, "tie": 0}[m1]
                    cats["tie" if v == 0 else "resolved"] += 1; vals.append(v)
                else:
                    cats["unresolved"] += 1; vals.append(None)
            per_item[i] = vals
        res = {"items": len(items), "seed_pairs": cats}
        if cats["unattempted"]:
            res["test"] = "not tested (pairs not generated or not judged in both orders)"
        else:
            num = lambda vals, fill: sum(fill if v is None else (0 if v == "missing" else v) for v in vals)
            res["test"] = sign([num(v, 0) for v in per_item.values()])
            # bounds vary unresolved judgments only (both finals exist); missing outputs stay out of every score
            res["bound_unresolved_to_second"] = sign([num(v, -1) for v in per_item.values()])
            res["bound_unresolved_to_first"] = sign([num(v, 1) for v in per_item.values()])
            if comp == "b_vs_c":
                z = [num(per_item[i], 0) for i in items if str(items[i]["original_complexity_score"]) == "0"]
                res["stratum_score0_newly_routed_by_d"] = {"items": len(z), "test": sign(z)}
        out[comp] = res
    ps = [out[c]["test"]["p"] if isinstance(out[c]["test"], dict) else None for c in ("d_vs_a", "b_vs_a")]
    out["d_vs_a"]["p_holm"], out["b_vs_a"]["p_holm"] = holm(ps)
    return out


def e4_cells(gcr_dir):
    import r2_judge_e4 as J
    V21 = RUNS / "v21"
    G, PGCR, PG = J.load(V21 / "orig350_ext_v3single_ax7.jsonl"), J.load(V21 / "orig350_ext_rbov3.jsonl"), J.load(V21 / "orig350_ext_rbov3.jsonl", draft=True)
    GCR = J.load(Path(gcr_dir) / "orig350_ext_v21gcr.jsonl")
    return {"checking": (GCR, G), "interaction": (PGCR, PG), "planning": (PG, G), "overall": (PGCR, G)}


def e4(out_dir, drop=None, gcr_dir=None):
    lp = Path(out_dir) / "e4_judgments.jsonl"
    rows = jl(lp) if lp.exists() else []
    bank = [x["row"] for x in map(json.loads, (REV / "rbo_s_v1/bank_orig350.jsonl").read_text(encoding="utf-8").splitlines())]
    keep = [j for j in ("claude", "gemini", "kimi") if j != drop]
    try:
        cells = e4_cells(gcr_dir or (RUNS / "v21"))
    except (SystemExit, FileNotFoundError) as e:
        return {"status": f"not tested: cells unavailable ({e})"}

    def panel(r):
        if drop:
            labs = [(r["judges"].get(j) or {}).get("label") for j in keep]
            lab = labs[0] if labs[0] is not None and labs[0] == labs[1] else None
        else:
            lab = r["panel"] if r["panel"] in ("x", "y", "tie") else None
        return None if lab is None else {"x": 1, "y": -1, "tie": 0}[lab]
    logged = {(r["contrast"], r["row"]): r for r in rows}
    S, cats = {}, {}
    for c, (X, Y) in cells.items():
        S[c], k = {}, {"identical": 0, "resolved": 0, "tie": 0, "unresolved": 0, "unattempted": 0}
        for b in bank:
            if X[b].strip() == Y[b].strip():
                S[c][b] = 0; k["identical"] += 1  # identity is known from the cells; never varied
            elif (c, b) in logged:
                v = panel(logged[(c, b)])
                S[c][b] = v
                k["unresolved" if v is None else ("tie" if v == 0 else "resolved")] += 1
            else:
                S[c][b] = "absent"; k["unattempted"] += 1
        cats[c] = k
    res = {}
    for c in ("checking", "planning", "overall"):
        vals = [v for v in S[c].values() if v not in (None, "absent")]
        un = sum(1 for v in S[c].values() if v is None)
        r = {"pairs": cats[c]}
        if cats[c]["unattempted"]:
            r["test"] = "not tested (incomplete coverage)"
        else:
            r.update(test=sign(vals), bound_to_first=sign(vals + [1] * un), bound_to_second=sign(vals + [-1] * un))
        res[c] = r
    if cats["checking"]["unattempted"] or cats["interaction"]["unattempted"]:
        res["interaction"] = {"pairs": cats["interaction"], "test": "not tested (incomplete coverage)"}
    else:
        feas = lambda v: [v] if v is not None else [-1, 0, 1]
        d = [S["interaction"][b] - S["checking"][b] for b in bank if S["interaction"][b] is not None and S["checking"][b] is not None]
        lo = [min(feas(S["interaction"][b])) - max(feas(S["checking"][b])) for b in bank]
        hi = [max(feas(S["interaction"][b])) - min(feas(S["checking"][b])) for b in bank]
        res["interaction"] = {"pairs": cats["interaction"], "both_resolved": len(d), "test": sign(d), "bound_low": sign(lo), "bound_high": sign(hi),
                              "label": "difference in pairwise preference scores (not an interaction on a common quality scale)"}
    tested = [c for c in ("checking", "interaction") if isinstance(res[c]["test"], dict)]
    if len(tested) < 2:  # registered rule: an incomplete primary block yields no primary test and no adjusted p-values
        for c in ("checking", "interaction"):
            if isinstance(res[c].get("test"), dict):
                res[c]["descriptive_only"] = res[c].pop("test")
            res[c]["test"] = "not tested (primary block incomplete)"
    if len(tested) == 2:
        adj = holm([res["checking"]["test"]["p"], res["interaction"]["test"]["p"]])
        res["checking"]["p_holm"], res["interaction"]["p_holm"] = adj
    for c, (X, Y) in cells.items():
        res.setdefault(c, {})["mean_chars"] = {"first": sum(len(X[b]) for b in bank) / len(bank), "second": sum(len(Y[b]) for b in bank) / len(bank)}
    res["drift"] = e4_drift(rows)
    return res


def e4_drift(rows):
    sys.path.insert(0, str(REV / "rbo_s_v1"))
    import gen_judge as GJ
    sept = {}
    for l in (REV / "rbo_s_v1/runs/judge_cache.jsonl").read_text(encoding="utf-8").splitlines():
        try:
            x = json.loads(l); sept[x["key"]] = x
        except json.JSONDecodeError:
            pass
    items = {x["row"]: x for x in map(json.loads, (REV / "rbo_s_v1/bank_orig350.jsonl").read_text(encoding="utf-8").splitlines())}
    old = {k: {x["row"]: x["text"] for x in jl(REV / f"rbo_s_v1/runs/orig350_ext_{k}.jsonl")} for k in ("rbov3", "v3single_ax7")}
    agree = tot = 0
    for r in rows:
        if r["contrast"] != "rejudge":
            continue
        x, y, it_ = old["rbov3"][r["row"]], old["v3single_ax7"][r["row"]], items[r["row"]]
        per = []
        for j in ("claude", "gemini", "kimi"):
            labs = []
            for a_, b_ in ((x, y), (y, x)):
                user = GJ.USER.format(instruction=it_["instruction"], input=it_["input"] or "(없음)", a=a_, b=b_)
                rec = sept.get(GJ._h(j, GJ.JC.JUDGES[j]["model"], GJ.SYSTEM, user))
                labs.append(rec.get("label") if rec else None)
            m1 = {"A": "x", "B": "y", "tie": "tie"}.get(labs[0]); m2 = {"A": "y", "B": "x", "tie": "tie"}.get(labs[1])
            per.append(m1 if m1 is not None and m1 == m2 else None)
        votes = [v for v in per if v]
        sp = next((l for l in set(votes) if votes.count(l) >= 2), None)
        now = r["panel"] if r["panel"] in ("x", "y", "tie") else None
        if sp is not None and now is not None:
            tot += 1; agree += sp == now
    return {"jointly_resolved": tot, "agreement": agree / tot if tot else None, "agreement_ci": cp(agree, tot),
            "material_drift": (agree / tot < 0.80) if tot else None}


def main():
    task = sys.argv[1]
    if task == "dryrun":  # outcome-blind check of file names and schemas: E1 code path on the 17 smoke items
        BANKDIR["tydi"], SUB["tydi"] = BANKDIR["tydi_smoke"], "dryrun_tydi"
        r = e1("tydi")
        print(json.dumps({k: (v if isinstance(v, str) else ("ok" if isinstance(v, (dict, float)) else v)) for k, v in r.items()}, indent=1))
        return
    fn = {"e1": lambda: e1(sys.argv[2]), "e2b": e2b, "e3": e3, "calibrate": calibrate, "e2a": e2a, "gate": gate, "e5": lambda: e5(sys.argv[2] if len(sys.argv) > 2 else "primary"),
          "e4": lambda: e4(sys.argv[2], sys.argv[4] if len(sys.argv) > 4 and sys.argv[3] == "--drop-judge" else None)}[task]
    res = fn()
    OUT.mkdir(exist_ok=True)
    tag = task if task in ("e2b", "e3", "e2a", "gate", "calibrate") or len(sys.argv) < 3 else f"{task}_{Path(sys.argv[2]).name}"
    (OUT / f"{tag}.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(res, ensure_ascii=False, indent=1)[:3000])


if __name__ == "__main__":
    main()
