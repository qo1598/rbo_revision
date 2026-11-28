"""R2 E4 judging (KoAlpaca 2x2, R7.6; 2026-11-26, revised after the pre-registration audit).

Panel: rbo_s_v1/gen_judge.py unchanged (claude-opus-5, gemini-3-1-pro, kimi-k3 via the billing-ai gateway, temperature 0;
both presentation orders per judge; a judge's label counts only if its two orders agree; panel label needs >= 2 votes,
otherwise unresolved; byte-identical outputs after strip() make no call and are labelled "identical").
Study cache: a fresh file <out>/e4_cache.jsonl (September judgments are not reused); drift re-judge: <out>/rejudge_cache.jsonl.

Cells (runs_r2/v21): G = orig350_ext_v3single_ax7.jsonl; P+G+CR = orig350_ext_rbov3.jsonl (v2.1 RBO); P+G = the "draft"
step of each P+G+CR trace; G+CR = <gcr_dir>/orig350_ext_v21gcr.jsonl. A missing draft, a missing row or a duplicate row
aborts before any call. The SHA-256 of every cell file is written to <out>/cells_sha256.json before the first call and
checked on every resume.
Order (fixed):
  1. primary block: items in order of SHA-256("rbo-r2-e4|primary|<row>"); for each item the checking pair (G+CR vs G)
     then the interaction pair (P+G+CR vs P+G);
  2. planning (P+G vs G), 3. overall (P+G+CR vs G): items in order of SHA-256("rbo-r2-e4|<contrast>|<row>");
  4. drift re-judge: the first 50 non-identical September pairs (rbo_s_v1/runs RBO vs single A.X) by
     SHA-256("rbo-r2-e4|rejudge|<row>").
Budget: credits are estimated per recorded call from credits_per_call.json (written after the calibration) or, before
it exists, from the September estimates (claude 2300, gemini 900, kimi 2700). Every call, including calibration and
retried calls, is debited. Deadline, calibration count and cap are checked before every outbound request.
Calibration rule (frozen): the gateway balance is read before and after the calibration; with D = balance drop and
E = sum over judges of (calls_j x September estimate_j), every judge's rate becomes September estimate_j x D / E.
The drift re-judge is optional and runs only if the estimate leaves room under the cap. Judging stops at an item boundary when the estimate plus the next item's worst case would
exceed the cap (an estimate; the hard limit is the gateway balance). --calibrate N stops after N recorded calls.
Deadline: no pair is started after 2026-12-30 23:59:59 KST.
Fallback: --drop-judge NAME (a judge failing closed) continues with the two remaining judges, which must both agree; every
row stores per-judge labels so the analysis rescores all pairs from the surviving judges. A second failing judge stops
judging; remaining pairs are missing.
No win rate is printed while judging. Usage: python r2_judge_e4.py OUT_DIR GCR_DIR [--cap 7000000] [--calibrate 20]
       [--drop-judge NAME]
"""
import sys, json, hashlib, argparse, collections, datetime as dt
from pathlib import Path

REV = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REV / "rbo_s_v1"))
import gen_judge as GJ

V21 = REV / "rbo_v3" / "runs_r2" / "v21"
BANK = REV / "rbo_s_v1" / "bank_orig350.jsonl"
OLD = REV / "rbo_s_v1" / "runs"
SEPT_CREDITS = {"claude": 2300, "gemini": 900, "kimi": 2700}
DEADLINE = dt.datetime(2026, 12, 30, 14, 59, 59, tzinfo=dt.timezone.utc)


def load(path, draft=False):
    out = {}
    for l in Path(path).read_text(encoding="utf-8").splitlines():
        r = json.loads(l)
        if r["row"] in out:
            raise SystemExit(f"ABORT: duplicate row {r['row']} in {Path(path).name}")
        if draft:
            d = [t for t in r.get("trace", []) if t.get("step") == "draft"]
            if len(d) != 1 or "answer" not in d[0]:
                raise SystemExit(f"ABORT: row {r['row']} has no single draft step in {Path(path).name}")
            out[r["row"]] = d[0]["answer"]
        else:
            out[r["row"]] = r["text"]
    return out


def hkey(tag, row):
    return hashlib.sha256(f"rbo-r2-e4|{tag}|{row}".encode("utf-8")).hexdigest()


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out_dir", type=Path)
    ap.add_argument("gcr_dir", type=Path)
    ap.add_argument("--cap", type=int, default=7_000_000)
    ap.add_argument("--calibrate", type=int, default=0)
    ap.add_argument("--drop-judge", choices=("claude", "gemini", "kimi"), default=None)
    ap.add_argument("--set-rates", type=float, default=None, metavar="BALANCE_DROP",
                    help="after the calibration: write credits_per_call.json from the observed balance drop (frozen rule)")
    a = ap.parse_args()
    a.out_dir.mkdir(parents=True, exist_ok=True)
    if a.set_rates is not None:
        calls = collections.Counter(json.loads(l)["judge"] for l in (a.out_dir / "e4_cache.jsonl").read_text(encoding="utf-8").splitlines() if l.strip())
        E = sum(calls[j] * SEPT_CREDITS[j] for j in calls)
        rates = {j: SEPT_CREDITS[j] * a.set_rates / E for j in SEPT_CREDITS}
        (a.out_dir / "credits_per_call.json").write_text(json.dumps(rates, indent=1))
        print("calibration calls", dict(calls), "rates", rates); return
    items = {x["row"]: x for x in map(json.loads, BANK.read_text(encoding="utf-8").splitlines())}
    files = {"G": V21 / "orig350_ext_v3single_ax7.jsonl", "PGCR": V21 / "orig350_ext_rbov3.jsonl",
             "GCR": a.gcr_dir / "orig350_ext_v21gcr.jsonl", "G_Sept": OLD / "orig350_ext_v3single_ax7.jsonl",
             "RBO_Sept": OLD / "orig350_ext_rbov3.jsonl"}
    hashes = {k: sha(p) for k, p in files.items()}
    hp = a.out_dir / "cells_sha256.json"
    if hp.exists() and json.loads(hp.read_text()) != hashes:
        raise SystemExit("ABORT: a cell file changed since judging started")
    hp.write_text(json.dumps(hashes, indent=1))
    G, PGCR, PG, GCR = load(files["G"]), load(files["PGCR"]), load(files["PGCR"], draft=True), load(files["GCR"])
    OG, OR = load(files["G_Sept"]), load(files["RBO_Sept"])
    for name, cell in (("G", G), ("P+G+CR", PGCR), ("P+G", PG), ("G+CR", GCR)):
        if set(cell) != set(items):
            raise SystemExit(f"ABORT: cell {name} rows differ from the bank ({len(cell)} vs {len(items)})")
    pairs = {"checking": (GCR, G, "G+CR", "G"), "interaction": (PGCR, PG, "P+G+CR", "P+G"),
             "planning": (PG, G, "P+G", "G"), "overall": (PGCR, G, "P+G+CR", "G"), "rejudge": (OR, OG, "RBO_Sept", "G_Sept")}
    rows = sorted(items, key=lambda r: hkey("primary", r))
    plan = [(c, r) for r in rows for c in ("checking", "interaction")]
    for c in ("planning", "overall"):
        plan += [(c, r) for r in sorted(items, key=lambda r: hkey(c, r))]
    rj = [r for r in sorted(items, key=lambda r: hkey("rejudge", r)) if OR[r].strip() != OG[r].strip()][:50]
    plan += [("rejudge", r) for r in rj]

    if a.drop_judge:
        fl = a.out_dir / "judge_failures.jsonl"
        logged = fl.exists() and any(a.drop_judge in l for l in fl.read_text(encoding="utf-8").splitlines())
        if not logged:
            raise SystemExit(f"ABORT: no logged fail-closed trigger for {a.drop_judge}; the fallback needs one")
        GJ.JUDGES = [j for j in GJ.JUDGES if j != a.drop_judge]
    cpc_path = a.out_dir / "credits_per_call.json"
    cpc = json.loads(cpc_path.read_text()) if cpc_path.exists() else dict(SEPT_CREDITS)
    worst = max(cpc[j] for j in GJ.JUDGES) * 2 * len(GJ.JUDGES) * 2  # an item can need two pairs (primary block)
    new_calls = collections.Counter()
    state = {"spent": 0.0}
    orig_chat = GJ.JC.chat

    class StopJudging(Exception):
        pass

    def guarded_chat(judge, system, user, **kw):
        """Every outbound judge request (gen_judge calls JC.chat once per order; JC.chat's own transport retries are
        not billed answers) is checked against the deadline, the calibration count and the cap before it is sent."""
        if dt.datetime.now(dt.timezone.utc) > DEADLINE:
            raise StopJudging("deadline")
        if a.calibrate and sum(new_calls.values()) >= a.calibrate:
            raise StopJudging("calibration calls reached")
        if state["spent"] + cpc[judge] > a.cap:
            raise StopJudging("cap")
        return orig_chat(judge, system, user, **kw)
    GJ.JC.chat = guarded_chat
    orig_append = GJ._append

    def counting_append(rec):
        new_calls[rec["judge"]] += 1
        orig_append(rec)
    GJ._append = counting_append
    log_path = a.out_dir / "e4_judgments.jsonl"
    done = set()
    if log_path.exists():
        for l in log_path.read_text(encoding="utf-8").splitlines():
            r = json.loads(l)
            done.add((r["contrast"], r["row"]))
    spent_path = a.out_dir / "credits_spent.json"
    spent = json.loads(spent_path.read_text())["credits"] if spent_path.exists() else 0.0
    state["spent"] = spent
    current_cache = None
    last_row = None
    for c, r in plan:
        if (c, r) in done:
            continue
        want_cache = a.out_dir / ("rejudge_cache.jsonl" if c == "rejudge" else "e4_cache.jsonl")
        if want_cache != current_cache:
            GJ.CACHE, GJ._cache, current_cache = want_cache, None, want_cache
        item_boundary = (c != "interaction")  # in the primary block the checking and interaction pairs of an item stay together
        if item_boundary:
            if a.calibrate and sum(new_calls.values()) >= a.calibrate:
                print("calibration calls recorded:", dict(new_calls)); return
            if spent + worst > a.cap:
                print(f"STOP at cap: credits~{spent:.0f}; next {c}"); return
            if dt.datetime.now(dt.timezone.utc) > DEADLINE:
                print("STOP: judging deadline"); return
        if c == "rejudge" and spent + worst > a.cap:
            print("drift re-judge skipped: credits reserved for registered contrasts are exhausted (drift is optional)"); return
        X, Y, xn, yn = pairs[c]
        before = collections.Counter(new_calls)
        try:
            res = GJ.judge_pair(items[r], X[r], Y[r])
        except StopJudging as e:
            made = new_calls - before
            spent += sum(n * cpc[j] for j, n in made.items())
            spent_path.write_text(json.dumps({"credits_estimated": True, "credits": spent}))
            print(f"STOP ({e}) inside {c} row {r}; this pair stays unjudged (its recorded calls are cached)"); return
        except SystemExit as e:  # gen_judge fails closed on HTTP 401/402/403/429: log the trigger for the registered fallback
            made = new_calls - before
            spent += sum(n * cpc[j] for j, n in made.items())
            spent_path.write_text(json.dumps({"credits_estimated": True, "credits": spent}))
            with (a.out_dir / "judge_failures.jsonl").open("a", encoding="utf-8") as f:
                f.write(json.dumps({"at_utc": dt.datetime.now(dt.timezone.utc).isoformat(), "contrast": c, "row": r,
                                    "error": str(e)[:300], "judges_used": list(GJ.JUDGES)}) + "\n")
            raise
        made = new_calls - before
        spent += sum(n * cpc[j] for j, n in made.items())
        state["spent"] = spent
        spent_path.write_text(json.dumps({"credits_estimated": True, "credits": spent}))
        with log_path.open("a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps({"contrast": c, "row": r, "x": xn, "y": yn, "panel": res["panel"], "judges": res["judges"],
                                "judges_used": list(GJ.JUDGES), "new_calls": dict(made),
                                "x_chars": len(X[r]), "y_chars": len(Y[r])}, ensure_ascii=False) + "\n")
        done.add((c, r))
    print("all planned pairs logged; credits~", round(spent), "calls this session:", dict(new_calls))


if __name__ == "__main__":
    main()
