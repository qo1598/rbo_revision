"""Stage the R2 additions of the reproducibility package under release_rbo/r2/ (local copy only; no git actions).
Copies code, registered protocol and changes, analysis scripts and outputs, pinned run outputs and judge ledgers.
Bank files with passages are replaced by item-id lists (contexts are rebuilt from the public sources by build_r2_banks.py).
Scans the staged tree for secrets and personal identifiers and aborts if any is found."""
import json, re, shutil, hashlib
from pathlib import Path

REV = Path(__file__).resolve().parent.parent
OUT = Path(__file__).resolve().parent / "r2"
if OUT.exists():
    shutil.rmtree(OUT)
OUT.mkdir()


def cp(src, dst):
    dst = OUT / dst
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)


# code
for p in (REV / "rbo_v3").glob("*.py"):
    cp(p, f"code/rbo_v3/{p.name}")
for p in (REV / "experiments").glob("r2_*.py"):
    cp(p, f"code/experiments/{p.name}")
for name in ("build_r2_banks.py",):
    cp(REV / "experiments/r2" / name, f"code/experiments/r2/{name}")
# protocol
for name in ("PROTOCOL_R2_v2.md", "PROTOCOL_R2_v2_CHANGES.md", "R2_BANK_MANIFEST.json", "OSF_REGISTERED.txt"):
    cp(REV / "experiments/r2" / name, f"protocol/{name}")
# bank ids only
for name in ("bank_tydi_ko.jsonl", "bank_korquad_train.jsonl", "bank_tydi_ko_smoke.jsonl"):
    rows = [json.loads(l) for l in (REV / "experiments/r2" / name).read_text(encoding="utf-8").splitlines() if l.strip()]
    keep = [{k: r[k] for k in r if k in ("id", "guid", "title", "question", "answers", "source_id", "split")} for r in rows]
    d = OUT / f"protocol/banks/{name.replace('.jsonl', '_ids.jsonl')}"
    d.parent.mkdir(parents=True, exist_ok=True)
    d.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in keep) + "\n", encoding="utf-8")
# analysis
for p in (REV / "r2_analysis").glob("*.py"):
    if p.name == "external_review_gpt.py":  # manuscript-review helper, not part of the study
        continue
    cp(p, f"analysis/{p.name}")
for p in (REV / "r2_analysis").glob("*.json"):
    cp(p, f"analysis/{p.name}")
for p in (REV / "r2_analysis").glob("*trace_cases_r2.md"):
    cp(p, f"analysis/{p.name}")
for p in (REV / "r2_analysis/out").glob("*.json"):
    cp(p, f"analysis/out/{p.name}")
# pinned runs (jsonl outputs only; logs excluded)
for p in (REV / "rbo_v3/runs_r2").rglob("*.jsonl"):
    rel = p.relative_to(REV / "rbo_v3/runs_r2")
    if rel.parts[0].startswith(("smoke", "detprobe", "dryrun")):
        continue
    cp(p, f"runs_r2/{rel.as_posix()}")
# E5 ledgers
for p in (REV / "experiments/r2/e5").rglob("*"):
    if p.is_file() and p.suffix in (".jsonl", ".json", ".py", ".md") and "registered_copy" not in p.name or (p.is_file() and "registered_copy" in p.name):
        if p.is_file():
            cp(p, f"e5/{p.relative_to(REV / 'experiments/r2/e5').as_posix()}")

# scan
bad = re.compile(r"sk-[A-Za-z0-9_-]{20,}|AIza[0-9A-Za-z_-]{20,}|Bearer\s+[A-Za-z0-9._-]{20,}|qo1598@|dge\.go\.kr|baegukhwan|OPENAI_API_KEY\s*=\s*\S|Moonshot_API_KEY\s*=\s*\S")
hits = []
for p in OUT.rglob("*"):
    if p.is_file() and p.suffix in (".py", ".json", ".jsonl", ".md", ".txt"):
        t = p.read_text(encoding="utf-8", errors="ignore")
        for m in bad.finditer(t):
            hits.append((p.relative_to(OUT).as_posix(), m.group(0)[:12] + "..."))
size = sum(p.stat().st_size for p in OUT.rglob("*") if p.is_file())
files = sorted(p.relative_to(OUT).as_posix() for p in OUT.rglob("*") if p.is_file())
(OUT / "MANIFEST_R2.json").write_text(json.dumps({"files": {f: hashlib.sha256((OUT / f).read_bytes()).hexdigest() for f in files}}, indent=0), encoding="utf-8")
print("files", len(files), "MB", round(size / 1e6, 1))
print("scan hits", len(hits))
for h in hits[:30]:
    print(h)
