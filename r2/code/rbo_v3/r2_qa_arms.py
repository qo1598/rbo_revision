"""R2 E2b (within-task verifiability, QA): one planner + generator draft per item, then three repair arms (2026-11-26).

Arms, all from the same plan and draft (v2.1 prompts and models, rbo_qa21.py):
  tool : the v2.1 controller unchanged (code checks grounded/short/non_refusal, then the sLM judgment only if all
         code checks pass; extraction repair after a code-check failure, re-answer after an sLM failure; gate as v2.1).
  slm  : sLM judgment on every draft and candidate (code checks not used for flagging, repair or the gate);
         re-answer after an sLM failure; gate: accept only if the candidate's verdict is True and the draft's was not.
  none : the draft.
Code-check results are still recorded for every answer in every arm (analysis only).
Usage (through run_r2.py, which selects the bank): python run_r2.py --bank DIR r2_qa_arms SUBDIR main P G C R
"""
import sys, json, re
import rbo_qa21 as Q
from common import RUNS, journal

ROUNDS = Q.ROUNDS


def _slm(call, x, plan, C, a, raws):
    raw = call("checker", C, Q.CHECK.format(context=x["context"], question=x["question"], plan=plan, answer=a), 200, fmt="json")
    raws.append(raw)
    try:
        j = json.loads(re.search(r"\{.*\}", raw, re.S).group(0))
        p = j.get("pass") if isinstance(j, dict) else None
        return (p if isinstance(p, bool) else None), (str(j.get("why", ""))[:200] if isinstance(j, dict) else None)
    except Exception:
        return None, None


def tool_arm(call, x, plan, ans, G, C, R):
    """Exact copy of the rbo_qa21.rbo loop after the draft."""
    raws, trace = [], []

    def check(a):
        t = Q.tools(a, x)
        why = None
        if all(t.values()):
            t["llm"], why = _slm(call, x, plan, C, a, raws)
        else:
            t["llm"] = False
            why = "본문에 그대로 있지 않거나 너무 길거나 답을 거부함"
        return t, why

    res, why = check(ans)
    trace.append({"step": "draft", "answer": ans, "check": res, "checker_raw": raws[:]})
    for rnd in range(ROUNDS):
        fails = [k for k, v in res.items() if v is False]
        if not fails:
            trace.append({"step": "stop", "reason": "all_pass" if res.get("llm") is not None else "checker_unparsable"})
            break
        if not all(res[k] for k in ("grounded", "short", "non_refusal")):
            mode, cand = "extract", Q.clean(call("extractor", G, Q.EXTRACT.format(context=x["context"], question=x["question"], answer=ans, why=why)))
        else:
            mode, cand = "reanswer", Q.clean(call("reviser", R, Q.REANSWER.format(context=x["context"], question=x["question"], plan=plan, answer=ans, why=why)))
        n0 = len(raws)
        cres, cwhy = check(cand)
        score = lambda r: sum(v is True for v in r.values())
        accept = score(cres) > score(res) and all(cres[k] is True for k, v in res.items() if v is True)
        trace.append({"step": f"revise{rnd+1}", "mode": mode, "answer": cand, "check": cres, "checker_raw": raws[n0:], "accepted": accept})
        if not accept:
            break
        ans, res, why = cand, cres, cwhy
    return ans, trace


def slm_arm(call, x, plan, ans, C, R):
    raws, trace = [], []
    v, why = _slm(call, x, plan, C, ans, raws)
    trace.append({"step": "draft", "answer": ans, "llm": v, "tools": Q.tools(ans, x), "checker_raw": raws[:]})
    for rnd in range(ROUNDS):
        if v is not False:
            trace.append({"step": "stop", "reason": "pass" if v is True else "checker_unknown"})
            break
        cand = Q.clean(call("reviser", R, Q.REANSWER.format(context=x["context"], question=x["question"], plan=plan, answer=ans, why=why)))
        n0 = len(raws)
        cv, cwhy = _slm(call, x, plan, C, cand, raws)
        accept = cv is True
        trace.append({"step": f"revise{rnd+1}", "mode": "reanswer", "answer": cand, "llm": cv, "tools": Q.tools(cand, x), "checker_raw": raws[n0:], "accepted": accept})
        if not accept:
            break
        ans, v, why = cand, cv, cwhy
    return ans, trace


def main():
    split, P, G, C, R = sys.argv[1:6]
    name = f"e2b_{P}-{G}-{C}-{R}"
    keys = set(json.loads((Q.HERE / "SPLIT_KORQUAD.json").read_text())[split])
    done, add = journal(RUNS / f"{name}.jsonl")
    for x in Q.items():
        if x["key"] not in keys or x["key"] in done:
            continue
        shared = Q.Caller()
        plan = shared("planner", P, Q.PLAN.format(question=x["question"]), 200).strip()
        draft = Q.clean(shared("generator", G, Q.GEN.format(instruction=x["instruction"], context=x["context"], plan=plan.replace("\n", " "))))
        rec = {"id": x["key"], "guid": x.get("guid"), "plan": plan, "draft": draft, "calls_shared": shared.calls, "arms": {}}
        ct, cs = Q.Caller(), Q.Caller()
        for arm, fn, c in (("tool", lambda: tool_arm(ct, x, plan, draft, G, C, R), ct), ("slm", lambda: slm_arm(cs, x, plan, draft, C, R), cs)):
            ans, trace = fn()
            rec["arms"][arm] = {"answer": ans, "em": Q.official_scores(ans, x["answers"])["em"], "trace": trace, "calls": c.calls}
        rec["arms"]["none"] = {"answer": draft, "em": Q.official_scores(draft, x["answers"])["em"]}
        add(rec)
    rows = [done[k] for k in keys if k in done]
    print(name, len(rows), {a: round(sum(r["arms"][a]["em"] for r in rows) / max(1, len(rows)), 3) for a in ("tool", "slm", "none")})


if __name__ == "__main__":
    main()
