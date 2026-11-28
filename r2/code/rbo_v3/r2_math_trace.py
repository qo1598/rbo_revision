"""R2 HRM8K trace rerun (R7.2 / R7.10 trace analyses; 2026-11-26): the locked rbo_math.py, unchanged, with every
model call's full text and prompt-token count stored in the call log, so solutions, checker programs and revisions can
be analysed. The program is executed from the stored text by the same run_code as in the run. Outputs are written to
runs_r2/<subdir>/hrm8k_<name>.jsonl (same record format plus calls[i]["text"] and calls[i]["prompt_tokens"]).
Usage (through run_r2.py): python run_r2.py r2_math_trace SUBDIR SPLIT POLICY MODELS...  (arguments of rbo_math.py)
"""
import rbo_math as M
from common import chat


class TraceCaller(M.Caller):
    def __call__(self, role, mkey, content, max_tokens=1024, temperature=0.0, seed=0):
        try:
            r = chat(mkey, [{"role": "user", "content": content}], max_tokens=max_tokens, temperature=temperature, seed=seed)
        except Exception as e:  # identical failure handling to rbo_math.Caller
            self.calls.append({"role": role, "model": mkey, "error": str(e)[:200], "output_tokens": 0, "seconds": 0})
            return ""
        self.calls.append({"role": role, "model": mkey, "output_tokens": r["output_tokens"], "seconds": r["seconds"],
                           "prompt_tokens": r["prompt_tokens"], "done_reason": r.get("done_reason"), "text": r["text"]})
        return r["text"]


M.Caller = TraceCaller


def main():
    M.main()  # run_r2 set common.RUNS before rbo_math was imported, so rbo_math.RUNS is already runs_r2/<subdir>
