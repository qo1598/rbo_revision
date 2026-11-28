"""R2 diagnostic (Q-W2/Q-M1, 2026-10-27): replay the FIRST checker call of stored RBO v2 runs with identical inputs
(greedy, same prompt template, same model, same format flag) and store the raw reply, to measure how often the
`pass` field is emitted as a non-boolean (e.g. the string "false"), which the original bool() conversion would have
counted as a pass. Confirmatory outputs are not modified. Usage: python checker_replay.py CONFIG"""
import sys, json
from pathlib import Path
H = Path(__file__).resolve().parents[1] / "rbo_v3"
sys.path.insert(0, str(H))
import rbo, rbo_qa
from common import chat, journal
OUT = Path(__file__).resolve().parent / "checker_replay"
S1 = H.parent / "rbo_s_v1"

def koal_request(x):
    return x["instruction"].strip() + (f"\n\n[입력]\n{x['input'].strip()}" if (x.get("input") or "").strip() else "")

def instr_jobs(run_file, prompts, C):
    for l in open(run_file, encoding="utf-8"):
        r = json.loads(l); t = r["trace"]
        reqs = t[0]["reqs"]
        if not reqs or len(t) < 2 or "check" not in t[1]:
            continue
        llm_idx = [i for i, q in enumerate(reqs, 1) if not q["tool"]]
        if not llm_idx:
            continue
        content = rbo.CHECK.format(prompt=prompts[r["id"]], answer=t[1]["answer"],
                                   reqs="\n".join(f"{i}. {reqs[i-1]['desc']}" for i in llm_idx))
        rec = t[1]["check"]
        yield r["id"], C, content, 600, None, {"llm_idx": llm_idx, "recorded": None if rec is None else {str(i): rec.get(str(i)) for i in llm_idx}}

def qa_jobs(run_file, C):
    bank = {x["key"]: x for x in rbo_qa.items()}
    for l in open(run_file, encoding="utf-8"):
        r = json.loads(l); d = r["trace"][0]; x = bank[r["id"]]
        if not all(d["check"][k] for k in ("grounded", "short", "non_refusal")):
            continue
        content = rbo_qa.CHECK.format(context=x["context"], question=x["question"], plan=d["plan"], answer=d["answer"])
        yield r["id"], C, content, 200, "json", {"recorded": d["check"]["llm"]}

def configs(name):
    import score_ifeval as S
    ifp = {x["key"]: x["prompt"] for x in S.items()}
    if name.startswith("ifeval:"):
        tag = name.split(":", 1)[1]; C = tag.split("-")[2]
        return instr_jobs(H / "runs" / f"ifeval_rboT2_{tag}.jsonl", ifp, C)
    if name == "koalpaca":
        kp = {x["row"]: koal_request(x) for x in map(json.loads, (S1 / "bank_orig350.jsonl").read_text(encoding="utf-8").splitlines())}
        return instr_jobs(S1 / "runs" / "orig350_ext_rbov3.jsonl", kp, "qwen8")
    if name.startswith("korquad:"):
        tag = name.split(":", 1)[1]; C = tag.split("-")[2]
        return qa_jobs(H / "runs" / f"korquad_rbo_{tag}.jsonl", C)
    raise SystemExit(name)

def main():
    name = sys.argv[1]
    done, add = journal(OUT / (name.replace(":", "_") + ".jsonl"))
    for id_, C, content, mt, fmt, meta in configs(name):
        if id_ in done:
            continue
        try:
            r = chat(C, [{"role": "user", "content": content}], max_tokens=mt, fmt=fmt)
            add({"id": id_, "model": C, "raw": r["text"], "done_reason": r["done_reason"], **meta})
        except Exception as e:
            add({"id": id_, "model": C, "raw": None, "error": str(e)[:200], **meta})
    print(name, len(done))

if __name__ == "__main__":
    main()
