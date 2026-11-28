"""R2 continuous run queue (2026-11-26). Runs R2_QUEUE.txt jobs one at a time, forever, so new jobs can be appended
while it is running.

Queue file syntax (one job per line, processed top to bottom; '#' lines are comments):
  RUN <args for run_r2.py>          run one job; journals resume, so a crashed job is simply re-listed
  WAIT_FILE <path>                  block until the file exists (e.g. the OSF-registration gate)
  WAIT_LOG <path> <text>            block until <text> appears in the file (e.g. the overnight queue's ALL_DONE)
  PY <script> <args>                run another Python script (path relative to revision/, cwd = its folder) after the
                                    same environment check as run_r2.py (Ollama version + locked model digests)
Each finished line is recorded (by its line text and occurrence number) in R2_QUEUE_DONE.txt, so editing or appending
lines never re-runs a finished job. A job that exits non-zero is recorded as FAILED and retried (journals resume) until it
has failed MAX_TRIES times in total; then it is left as failed and the queue moves on.
Registered block (added after the pre-registration audit): lines between "# ==== PHASE C BEGIN" and "# ==== PHASE C END ===="
run only if the SHA-256 of that block (text from the BEGIN line through the END line, LF) equals PHASE_C_QUEUE_SHA256.txt,
and no job of the block is started after PHASE_C_LAST_START (KST); such jobs are recorded as CUT. While a job runs, the
file runs_r2/GPU_BUSY exists; no other model-calling process is started by the authors while it exists.
Log: runs_r2/R2_QUEUE.log. Stop: create runs_r2/STOP (the current job finishes first).
"""
import subprocess, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
Q, DONE, LOG, STOP = HERE / "R2_QUEUE.txt", HERE / "R2_QUEUE_DONE.txt", HERE / "runs_r2" / "R2_QUEUE.log", HERE / "runs_r2" / "STOP"


def log(msg):
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + msg + "\n")


MAX_TRIES = 3
BEGIN, END = "# ==== PHASE C BEGIN", "# ==== PHASE C END ===="
PHASE_C_LAST_START = (2026, 12, 20, 23, 59, 59)  # KST


def block_hash(text):
    import hashlib
    i = text.index(BEGIN)
    j = text.index(END) + len(END) + 1
    return hashlib.sha256(text[i:j].encode("utf-8")).hexdigest()


def next_job():
    """Returns (key, line, in_registered_block)."""
    done = DONE.read_text(encoding="utf-8").splitlines() if DONE.exists() else []
    text = Q.read_text(encoding="utf-8")  # one snapshot: the job and the block hash come from the same read
    seen, in_c = {}, False
    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith(BEGIN):
            in_c = True
        elif line.startswith(END):
            in_c = False
        if not line or line.startswith("#"):
            continue
        seen[line] = seen.get(line, 0) + 1
        key = f"{seen[line]}\t{line}"
        st = [d.split("\t")[1] for d in done if d.endswith("\t" + key)]
        if "OK" in st or "CUT" in st or st.count("START") >= MAX_TRIES:
            continue
        return key, line, (block_hash(text) if in_c else None)
    return None, None, None


def phase_c_problem(got=None):
    want = (HERE / "PHASE_C_QUEUE_SHA256.txt")
    if not want.exists():
        return "PHASE_C_QUEUE_SHA256.txt missing"
    got = got or block_hash(Q.read_text(encoding="utf-8"))
    return None if got == want.read_text(encoding="utf-8").split()[0] else f"block hash {got[:12]} differs from registered"


def past_last_start():
    import datetime as dt
    kst = dt.timezone(dt.timedelta(hours=9))
    return dt.datetime.now(kst) > dt.datetime(*PHASE_C_LAST_START, tzinfo=kst)


def env_problem():
    """Same check as run_r2.py: Ollama version and every locked model digest."""
    import json, urllib.request
    try:
        lock = json.loads((HERE / "R2_ENVIRONMENT_LOCK.json").read_text(encoding="utf-8"))
        ver = json.loads(urllib.request.urlopen("http://127.0.0.1:11434/api/version").read())["version"]
        tags = {m["name"]: m["digest"] for m in json.loads(urllib.request.urlopen("http://127.0.0.1:11434/api/tags").read())["models"]}
    except Exception as e:
        return f"check failed: {e}"
    if ver != lock["ollama_version"]:
        return f"Ollama {ver}"
    bad = [k for k, d in lock["models"].items() if tags.get(k) != d]
    return f"digests {bad}" if bad else None


def mark(key, status):
    with open(DONE, "a", encoding="utf-8") as f:
        f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')}\t{status}\t{key}\n")


def main():
    (HERE / "runs_r2").mkdir(exist_ok=True)
    log("DAEMON START")
    idle = False
    while not STOP.exists():
        key, line, snap_hash = next_job()
        in_c = snap_hash is not None
        if line is None:
            if not idle:
                log("queue empty; waiting for new lines")
                idle = True
            time.sleep(120)
            continue
        idle = False
        op, _, rest = line.partition(" ")
        if op == "WAIT_FILE":
            f = HERE / rest  # relative paths are relative to this folder
            if f.exists() and in_c and phase_c_problem(snap_hash):
                log("registered block hash differs; waiting"); time.sleep(600); continue
            if f.exists() and in_c:
                # registration attestation: the file must contain the registered block hash
                want = (HERE / "PHASE_C_QUEUE_SHA256.txt").read_text(encoding="utf-8").split()[0]
                if want not in f.read_text(encoding="utf-8", errors="replace"):
                    log("registration file lacks the registered block hash; waiting"); time.sleep(300); continue
            if f.exists():
                mark(key, "OK"); log(f"gate passed: {rest}")
            else:
                time.sleep(300)
            continue
        if op == "WAIT_LOG":
            path, _, text = rest.partition(" ")
            if (HERE / path).exists() and text in (HERE / path).read_text(encoding="utf-8", errors="replace"):
                mark(key, "OK"); log(f"gate passed: {text} in {path}")
            else:
                time.sleep(300)
            continue
        if op not in ("RUN", "PY", "WAIT_FILE", "WAIT_LOG"):
            for _ in range(MAX_TRIES):
                mark(key, "START"); mark(key, "FAILED")
            log(f"unknown op, skipped: {line}")
            continue
        if in_c:
            bad = phase_c_problem(snap_hash)
            if bad:
                log(f"registered block not run: {bad}; waiting"); time.sleep(600); continue
            att = HERE / "../experiments/r2/OSF_REGISTERED.txt"
            if not att.exists() or snap_hash not in att.read_text(encoding="utf-8", errors="replace"):
                log("registration attestation missing or not bound to this block; waiting"); time.sleep(600); continue
            if past_last_start():
                mark(key, "CUT"); log(f"CUT (last start date passed): {rest}"); continue
        log(f"START {op} {rest}")
        t = time.time()
        if op == "PY":
            bad = env_problem()
            if bad:
                mark(key, "START"); mark(key, "FAILED"); log(f"FAILED environment check ({bad}): {rest}"); time.sleep(60)
                continue
            script, *args = rest.split()
            sp = (HERE.parent / script).resolve()
            # the child runs under the GPU lock via gpu_lock.run_locked
            cmd, cwd = [sys.executable, "-u", str(HERE / "gpu_lock.py"), str(sp)] + args, sp.parent
        else:
            cmd, cwd = [sys.executable, "-u", str(HERE / "run_r2.py")] + rest.split(), HERE
        mark(key, "START")  # persisted before spawning; START records count against MAX_TRIES
        busy = HERE / "runs_r2" / "GPU_BUSY"
        busy.write_text(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {op} {rest}\n", encoding="utf-8")
        try:
            with open(HERE / "runs_r2" / "R2_QUEUE_stdout.log", "a", encoding="utf-8") as out:
                rc = subprocess.call(cmd, cwd=cwd, stdout=out, stderr=subprocess.STDOUT)
        finally:
            busy.unlink(missing_ok=True)
        status = "OK" if rc == 0 else "FAILED"
        mark(key, status)
        log(f"{status} rc={rc} {round((time.time() - t) / 3600, 2)}h {rest}")
    log("DAEMON STOP (STOP file)")


if __name__ == "__main__":
    main()
