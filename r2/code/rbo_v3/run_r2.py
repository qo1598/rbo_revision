"""Run a locked (v2) or v2.1 entry point with its outputs redirected to runs_r2/<subdir>/ (R2 revision, 2026-11-26).

Usage: python run_r2.py [--alias NAME=MODULE ...] [--model KEY=TAG ...] [--bank QA_BANK_DIR] MODULE SUBDIR ARGS...
  e.g. python run_r2.py rbo21 v21 confirm T2 qwen8 ax7 qwen8 qwen8
       python run_r2.py --alias rbo=rbo21 run_koalpaca v21 rbo      (KoAlpaca runner using v2.1)
       python run_r2.py --model qwen14=qwen3:14b run_single v21 confirm qwen14
No locked source file is changed. Before the module is imported, common.RUNS points to runs_r2/<subdir>, so every
module that does `from common import RUNS` writes there; module-level RUNS/OUT attributes are also redirected.
Aborts if the Ollama version or any locked model digest differs from R2_ENVIRONMENT_LOCK.json.
"""
import sys, json, importlib, urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
argv = sys.argv[1:]
aliases, models = {}, {}
bank = None
while argv and argv[0] in ("--alias", "--model", "--bank"):
    if argv[0] == "--bank":  # QA bank directory with bank.jsonl and SPLIT_KORQUAD.json (split "main")
        bank = Path(argv[1]).resolve()
    else:
        k, v = argv[1].split("=", 1)
        (aliases if argv[0] == "--alias" else models)[k] = v
    argv = argv[2:]
mod_name, sub, *args = argv

lock = json.load(open(HERE / "R2_ENVIRONMENT_LOCK.json"))
ver = json.loads(urllib.request.urlopen("http://127.0.0.1:11434/api/version").read())["version"]
if ver != lock["ollama_version"]:
    sys.exit(f"ABORT: Ollama {ver} != locked {lock['ollama_version']}")
tags = {m["name"]: m["digest"] for m in json.loads(urllib.request.urlopen("http://127.0.0.1:11434/api/tags").read())["models"]}
bad = [k for k, d in lock["models"].items() if tags.get(k) != d]
if bad:
    sys.exit(f"ABORT: model digest changed or missing: {bad}")

import gpu_lock
_lock = gpu_lock.acquire()  # exclusive lock shared by every local launcher; held until this process exits
out = HERE / "runs_r2" / sub
out.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(HERE))
import common
common.RUNS = out
for k, tag in models.items():
    if tag not in lock["models"] and tag + ":latest" not in lock["models"]:
        sys.exit(f"ABORT: model {tag} not in R2_ENVIRONMENT_LOCK.json")
    common.MODELS[k] = tag
for name, target in aliases.items():
    sys.modules[name] = importlib.import_module(target)
if bank is not None:
    # The QA modules are imported with the normal HERE (scorer path), then pointed at the bank; modules imported
    # afterwards (e.g. run_gpt4o_tasks) read the split file from common.HERE = bank.
    if not (bank / "bank.jsonl").exists() or not (bank / "SPLIT_KORQUAD.json").exists():
        sys.exit(f"ABORT: bad bank dir {bank}")
    import hashlib  # the staged files must equal the hashes in R2_BANK_MANIFEST.json (written by build_r2_banks.py)
    staged = json.load(open(bank.parent.parent / "R2_BANK_MANIFEST.json", encoding="utf-8"))["staged"][bank.name]
    for fn, want in staged.items():
        if hashlib.sha256((bank / fn).read_bytes()).hexdigest() != want:
            sys.exit(f"ABORT: {bank.name}/{fn} does not match R2_BANK_MANIFEST.json")
    for qa in ("rbo_qa", "rbo_qa21"):
        m = importlib.import_module(qa)
        m.BANK, m.HERE = bank / "bank.jsonl", bank
    common.HERE = bank
sys.argv = [mod_name + ".py"] + args
mod = importlib.import_module(mod_name)  # scripts without main() run here
for attr in ("RUNS", "OUT"):
    if hasattr(mod, attr):
        setattr(mod, attr, out)
if hasattr(mod, "main"):
    mod.main()
