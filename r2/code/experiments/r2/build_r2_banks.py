"""Build the R2 fresh QA banks before any model output (2026-11-26). No model is called.

TyDi QA GoldP Korean (primary, E1/E2b/E3): one question per title family.
  Pool: Korean rows (id prefix "korean-") of train + validation with at least one non-empty answer.
  Family: NFKC-normalised, whitespace-collapsed title.
  Excluded families: titles matching (same normalisation) any title of the existing KorQuAD bank used in this project,
  or any KLUE-MRC title (train + validation, HF klue/klue rev 349481ec, used in this project's development).
  Smoke set: the 17 families with the lowest SHA-256(salt|"smoke"|family) are set aside for pipeline checks only.
  Also excluded: families whose selected question's context overlaps (rule in overlaps(): a 50-character probe at every 25th offset, NFKC, whitespace
  removed, found among the reference contexts' 50-character substrings) any context of the existing KorQuAD bank.
  Selection: within each remaining family, the question with the lowest SHA-256(salt|id).
KorQuAD 1.0 train (secondary): one question per title; titles of the existing bank excluded (none overlap),
  questions whose context exactly matches an existing-bank context excluded, and titles matching any TyDi Korean
  title family excluded, so the two fresh banks share no title family; rows whose context overlaps (same rule) the existing KorQuAD bank or any TyDi
  bank or smoke context are excluded; a family whose selected context overlaps an already selected one is skipped; selection by the same hash rule; N = 1,000 families by lowest
  SHA-256(salt|"family"|title).
Staging: each bank is also written to qa_banks/<name>/bank.jsonl with SPLIT_KORQUAD.json {"main": [0..N-1]}, the
files the runners read (run_r2.py --bank); their hashes are in the manifest.
Item format and instruction suffix are identical to rbo_s_v1/bank_korquad.jsonl.
"""
import hashlib, json, unicodedata, re
from pathlib import Path
import pandas as pd

R = Path(__file__).resolve().parent
SC = R / "source_cache"
REV = R.parent.parent
SALT_T, SALT_K = "rbo-r2-tydi-2026-11-26", "rbo-r2-korquad-train-2026-11-26"
SUFFIX = "\n\n제공된 입력 문맥만 사용하여 정답 문자열만 출력하세요. 설명을 추가하지 마세요."


def h(s):
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def squash(t):
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", t or ""))


def shingles(t):
    """Every 50-character substring (step 1) of the NFKC, whitespace-removed text (the whole text if shorter)."""
    t = squash(t)
    return {t[i:i + 50] for i in range(0, max(1, len(t) - 49))}


def probes(t):
    """50-character substrings starting at every 25th offset (the whole text if shorter)."""
    t = squash(t)
    return {t[i:i + 50] for i in range(0, max(1, len(t) - 49), 25)}


def overlaps(ctx, index):
    """Overlap rule (frozen): a context overlaps a reference set if any of its probes occurs among the reference
    contexts' shingles. Every shared run of at least 74 characters is detected."""
    return bool(probes(ctx) & index)


def norm(t):
    return re.sub(r"\s+", " ", unicodedata.normalize("NFKC", t or "")).strip()


def item(r):
    ans = [a for a in list(r["answers"]["text"]) if a and a.strip()]
    return {"guid": r["id"], "title": r["title"], "question": r["question"], "instruction": r["question"] + SUFFIX,
            "context": r["context"], "answers": ans}


def write(path, items):
    text = "".join(json.dumps(x, ensure_ascii=False) + "\n" for x in items)
    path.write_text(text, encoding="utf-8", newline="\n")  # LF on every platform, so the file hash equals h(text)
    return h(text)


def main():
    bank = [json.loads(l) for l in (REV / "rbo_s_v1" / "bank_korquad.jsonl").read_text(encoding="utf-8").splitlines()]
    kq_titles, kq_ctx = {norm(b["title"]) for b in bank}, {b["context"] for b in bank}
    klue = pd.concat([pd.read_parquet(SC / "klue_mrc_titles" / f"{s}.parquet", columns=["title"]) for s in ("train", "validation")])
    klue_titles = {norm(t) for t in klue.title}

    # TyDi
    t = pd.concat([pd.read_parquet(SC / "tydi" / f"{s}.parquet") for s in ("train", "validation")])
    t = t[t.id.str.startswith("korean-")]
    rows = [r for _, r in t.iterrows() if any(a and a.strip() for a in r["answers"]["text"])]
    fam = {}
    for r in rows:
        fam.setdefault(norm(r["title"]), []).append(r)
    excl_kq = sorted(f for f in fam if f in kq_titles)
    excl_klue = sorted(f for f in fam if f in klue_titles and f not in kq_titles)
    old_win = set().union(*(shingles(b["context"]) for b in bank))
    pick0 = lambda rs, salt: min(rs, key=lambda r: h(salt + "|" + r["id"]))
    excl_ctx = sorted(f for f in fam if f not in kq_titles and f not in klue_titles and overlaps(pick0(fam[f], SALT_T)["context"], old_win))
    eligible = sorted(f for f in fam if f not in kq_titles and f not in klue_titles and f not in excl_ctx)
    smoke = set(sorted(eligible, key=lambda f: h(SALT_T + "|smoke|" + f))[:17])
    pick = lambda rs, salt: min(rs, key=lambda r: h(salt + "|" + r["id"]))
    main_items = [item(pick(fam[f], SALT_T)) for f in sorted(eligible, key=lambda f: h(SALT_T + "|order|" + f)) if f not in smoke]
    smoke_items = [item(pick(fam[f], SALT_T)) for f in sorted(smoke)]
    tydi_sha, smoke_sha = write(R / "bank_tydi_ko.jsonl", main_items), write(R / "bank_tydi_ko_smoke.jsonl", smoke_items)

    # KorQuAD train
    k = pd.read_parquet(SC / "korquad_train" / "train.parquet")
    tydi_titles = set(fam)
    tydi_win = set().union(*(shingles(x["context"]) for x in main_items + smoke_items))
    krows = [r for _, r in k.iterrows() if r["context"] not in kq_ctx and norm(r["title"]) not in kq_titles
             and not overlaps(r["context"], old_win) and not overlaps(r["context"], tydi_win)
             and norm(r["title"]) not in tydi_titles and any(a and a.strip() for a in r["answers"]["text"])]
    excl_tydi_rows = int(sum(norm(t) in tydi_titles for t in k.title))
    kfam = {}
    for r in krows:
        kfam.setdefault(norm(r["title"]), []).append(r)
    # families in hash order; a family whose selected question's context overlaps an already selected one is skipped
    k_items, k_win, k_skipped = [], set(), 0
    for f in sorted(kfam, key=lambda f: h(SALT_K + "|family|" + f)):
        x = item(pick(kfam[f], SALT_K))
        if overlaps(x["context"], k_win):
            k_skipped += 1
            continue
        k_items.append(x)
        k_win |= shingles(x["context"])
        if len(k_items) == 1000:
            break
    kq_sha = write(R / "bank_korquad_train.jsonl", k_items)
    # overlap audit (same rule): within each bank across title families, and TyDi main vs smoke; any hit aborts
    def within(items):
        idx, hits = {}, 0
        for n_, x in enumerate(items):
            for sh in shingles(x["context"]):
                idx.setdefault(sh, set()).add(n_)
        for n_, x in enumerate(items):
            if any(m != n_ for pr in probes(x["context"]) for m in idx.get(pr, ())):
                hits += 1
        return hits
    smoke_win = set().union(*(shingles(x["context"]) for x in smoke_items))
    audit = {"tydi_within": within(main_items), "korquad_train_within": within(k_items), "smoke_within": within(smoke_items),
             "tydi_main_vs_smoke": sum(overlaps(x["context"], smoke_win) for x in main_items),
             "korquad_train_vs_tydi": sum(overlaps(x["context"], tydi_win) for x in k_items),
             "tydi_vs_korquad_bank": sum(overlaps(x["context"], old_win) for x in main_items + smoke_items),
             "korquad_train_vs_korquad_bank": sum(overlaps(x["context"], old_win) for x in k_items)}
    if any(audit.values()):
        raise SystemExit(f"ABORT: overlap audit failed {audit}")
    staged = {}
    for name, its in (("tydi", main_items), ("tydi_smoke", smoke_items), ("korquad_train", k_items)):
        d = R / "qa_banks" / name
        d.mkdir(parents=True, exist_ok=True)
        staged[name] = {"bank.jsonl": write(d / "bank.jsonl", its)}
        split = json.dumps({"source": name, "main": list(range(len(its)))})
        (d / "SPLIT_KORQUAD.json").write_text(split, encoding="utf-8", newline="\n")
        staged[name]["SPLIT_KORQUAD.json"] = h(split)

    man = {"created": "2026-11-26", "script": "experiments/r2/build_r2_banks.py", "model_outputs_seen": False,
           "tydi": {"korean_rows_with_answer": len(rows), "families": len(fam), "excluded_korquad_bank_titles": len(excl_kq),
                    "excluded_klue_titles": len(excl_klue), "excluded_context_overlap_with_korquad_bank": len(excl_ctx), "eligible": len(eligible), "smoke": len(smoke_items),
                    "n": len(main_items), "bank_sha256": tydi_sha, "smoke_sha256": smoke_sha, "salt": SALT_T,
                    "excluded_titles": {"korquad_bank": excl_kq, "klue": excl_klue}},
           "korquad_train": {"eligible_rows": len(krows), "eligible_families": len(kfam), "n": len(k_items),
                             "excluded_rows_context_match": int(sum(c in kq_ctx for c in k.context)),
                             "excluded_rows_tydi_title": excl_tydi_rows, "skipped_families_within_bank_overlap": k_skipped, "bank_sha256": kq_sha, "salt": SALT_K},
           "staged": staged, "overlap_audit": audit}
    (R / "R2_BANK_MANIFEST.json").write_text(json.dumps(man, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({a: {k2: v for k2, v in b.items() if k2 != "excluded_titles"} for a, b in man.items() if isinstance(b, dict)}, indent=1))


if __name__ == "__main__":
    main()
