"""Exclusive lock for local model-calling runs (R2, 2026-11-26). Every local launcher (run_r2.py; queue PY jobs through
this file) takes an OS-level lock on runs_r2/GPU.lock; a second launcher fails immediately instead of sharing the GPU.
Usage as a wrapper: python gpu_lock.py SCRIPT ARGS...  (runs SCRIPT under the lock; exit code of SCRIPT)
"""
import msvcrt, os, subprocess, sys, time
from pathlib import Path

LOCK = Path(__file__).resolve().parent / "runs_r2" / "GPU.lock"


def acquire():
    LOCK.parent.mkdir(exist_ok=True)
    f = open(LOCK, "a+")
    try:
        f.seek(0)
        msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
    except OSError:
        sys.exit("ABORT: another local model-calling run holds the GPU lock")
    f.seek(0, 2)
    f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} pid {os.getpid()} {' '.join(sys.argv)}\n")
    f.flush()
    return f  # keep the handle open; the lock is released when the process exits


if __name__ == "__main__":
    _h = acquire()
    script, *args = sys.argv[1:]
    sys.exit(subprocess.call([sys.executable, "-u", script] + args, cwd=str(Path(script).resolve().parent)))
