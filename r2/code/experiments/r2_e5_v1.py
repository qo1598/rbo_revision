#!/usr/bin/env python3
"""R2 E5: RBO v1 Critiquer under lowered routing thresholds (reviewer comment R6.1), 2026-11-26.

Wraps the locked RBO v1 primary executor (run_protocol_primary.py; decoding, budgets and prompts unchanged) without
editing it. Only the condition "rbo_original_semantics" is run; each arm has its own run directory so call ids never
collide across arms. The stored v1 Generator drafts D0 (stage "g", experiments/v1/primary_run/attempts.jsonl) are
copied into each arm's call store before the run, so the drafts are held fixed; after the run every g call must be a
cache hit (asserted).

Arms
  a  original routing (score >= 1 -> Complex; 21 of 336 items)            seed 1701 only
  d  routing threshold lowered one step (score >= 0 -> Complex; 237 items) seed 1701 only
  b  every item on the Complex path, real Critiquer                       seeds 1701-1703
  c  every item on the Complex path, empty critique "[]" (no Critiquer call) seeds 1701-1703
Usage: python r2_e5_v1.py ARM [--run-root DIR] [--items smoke|primary] [--limit N]
  --items smoke uses the 14 pilot items with no seeded drafts (code-path check only; not data).
"""
from __future__ import annotations
import argparse, json, sys
from pathlib import Path

import run_protocol_primary as P
import run_protocol_pilot as rp
from resource_controller import ResourceController
from run_ollama_calls import installed_models, sha256_bytes, sha256_file, show_model

HERE = Path(__file__).resolve().parent
STORED = HERE / "v1" / "primary_run" / "attempts.jsonl"
ARMS = {"a": ((1701,), lambda s: s >= 1, False), "d": ((1701,), lambda s: s >= 0, False),
        "b": ((1701, 1702, 1703), lambda s: True, False), "c": ((1701, 1702, 1703), lambda s: True, True)}
COND = "rbo_original_semantics"
SEED_TAG = "v1/primary_run/attempts.jsonl"


class SeededStore(P.Store):
    """The locked Store, except that a Generator draft (stage "g") must come from the pre-seeded record: an uncached
    g call is forbidden (raises before any model call), so the drafts D0 are held fixed by construction."""
    seeded = False

    def call(self, call_id, item, condition, stage, model, prompt):
        if stage == "g" and self.seeded:
            recs = self.records.get(call_id, [])
            if len(recs) != 1 or recs[0].get("seeded_from") != SEED_TAG or recs[0]["status"] != "ok":
                raise SystemExit(f"ABORT: draft {call_id} is not exactly one seeded record")
            rec = recs[0]
            if sha256_bytes(rec["output"].encode()) != rec["output_sha256"]:
                raise SystemExit(f"ABORT: seeded draft {call_id} content hash mismatch")
            # the seeded record must answer exactly this request: item, seed, stage, model and prompt
            if (str(rec["item_id"]) != str(item["id"]) or int(rec["seed"]) != int(self.seed) or rec["stage"] != stage
                    or rec["model"] != model or rec["prompt_sha256"] != sha256_bytes(prompt.encode())):
                raise SystemExit(f"ABORT: seeded draft {call_id} does not match the request fingerprint")
            self.draft_hits = getattr(self, "draft_hits", 0) + 1
            return rec["output"], rec  # cache-only: no model request for a draft
        return super().call(call_id, item, condition, stage, model, prompt)


class EmptyCritiqueStore(SeededStore):
    """Arm c: the critique stage returns "[]" without calling the Critiquer; everything else is the locked Store."""
    def call(self, call_id, item, condition, stage, model, prompt):
        if stage == "critique":
            return "[]", {"call_id": call_id, "output_sha256": sha256_bytes(b"[]"), "done_reason": "not_called",
                          "truncated_by_completion_ceiling": False, "prompt_eval_count": 0, "eval_count": 0, "elapsed_wall_ns": 0}
        return super().call(call_id, item, condition, stage, model, prompt)


def seed_drafts(run: Path, ids: set[int], seeds) -> dict[str, str]:
    """Copy stored ok g-stage records of the rbo_original_semantics condition; returns call_id -> output_sha256."""
    want = {f"primary-s{s}-i{i}-{COND}-g" for s in seeds for i in ids}
    got = {}
    with STORED.open(encoding="utf-8") as f:
        for line in f:
            x = json.loads(line)
            if x["call_id"] in want and x["status"] == "ok" and x["call_id"] not in got:
                got[x["call_id"]] = x
    missing = want - set(got)
    if missing:
        raise SystemExit(f"ABORT: {len(missing)} stored drafts missing, e.g. {sorted(missing)[:3]}")
    path = run / "attempts.jsonl"
    if not path.exists():
        with path.open("w", encoding="utf-8", newline="\n") as f:
            for cid in sorted(got):
                f.write(json.dumps({**got[cid], "seeded_from": SEED_TAG}, ensure_ascii=False, sort_keys=True) + "\n")
    # validate the (possibly resumed) store: every wanted draft has exactly the seeded ok record with the stored hash
    have = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        x = json.loads(line)
        if x["call_id"] in want:
            have.setdefault(x["call_id"], []).append(x)
    bad = [c for c in want if len(have.get(c, [])) != 1 or have[c][0].get("seeded_from") != SEED_TAG
           or have[c][0]["output_sha256"] != got[c]["output_sha256"]]
    if bad:
        raise SystemExit(f"ABORT: seeded store invalid for {len(bad)} drafts, e.g. {bad[:3]}")
    return {cid: r["output_sha256"] for cid, r in got.items()}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("arm", choices=sorted(ARMS))
    ap.add_argument("--run-root", type=Path, default=HERE / "r2" / "e5")
    ap.add_argument("--items", choices=("primary", "smoke"), default="primary")
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()
    seeds, to_complex, empty = ARMS[args.arm]
    run = (args.run_root / (args.arm if args.items == "primary" else f"smoke_{args.arm}")).resolve()
    run.mkdir(parents=True, exist_ok=True)
    src = P.ITEMS if args.items == "primary" else HERE / "v1" / "pilot_item_manifest.json"
    items = json.loads(src.read_text(encoding="utf-8"))["items"]
    if args.limit:
        items = items[: args.limit]

    def route_for(item):
        return "Complex" if to_complex(item["original_complexity_score"]) else "Simple"

    orig_signals = rp.signals_mode

    def patched(instruction):  # same signals/mode/score; only the route follows the arm's threshold
        sig, mode, _route, score = orig_signals(instruction)
        return sig, mode, ("Complex" if to_complex(score) else "Simple"), score
    rp.signals_mode = patched

    host = "http://127.0.0.1:11434"
    tags = installed_models(host)
    for n, v in list(tags.items()):
        if n.endswith(":latest"):
            tags.setdefault(n[:-7], v)
    for m in P.MODELS:
        tags[m] = {**tags[m], **show_model(host, m)}
    manifest = {"schema_version": "rbo-r2-e5-run-manifest-v1", "arm": args.arm, "items": args.items, "seeds": list(seeds),
                "wrapper_sha256": sha256_file(Path(__file__).resolve()), "executor_sha256": sha256_file(HERE / "run_protocol_primary.py"),
                "pilot_module_sha256": sha256_file(HERE / "run_protocol_pilot.py"), "policy_sha256": sha256_file(P.POLICY),
                "items_sha256": sha256_file(src), "models": {m: tags[m]["digest"] for m in P.MODELS},
                "n_complex": sum(route_for(x) == "Complex" for x in items), "n_items": len(items)}
    mp = run / "run_manifest.json"
    if mp.exists():
        old = json.loads(mp.read_text(encoding="utf-8"))
        if {k: old[k] for k in manifest if k != "created"} != manifest:
            raise SystemExit("ABORT: manifest changed since the run started")
    else:
        P.atomic(mp, manifest, True)

    seeded = seed_drafts(run, {x["id"] for x in items}, seeds) if args.items == "primary" else {}
    controller = ResourceController(P.POLICY)
    results = run / "pipeline_results.jsonl"
    done = set()
    if results.exists():
        for line in results.read_text(encoding="utf-8").splitlines():
            if line.strip():
                x = json.loads(line); done.add((x["seed"], x["item_id"]))
    for seed in seeds:
        store = (EmptyCritiqueStore if empty else SeededStore)(run, host, tags, controller, seed)
        store.seeded = bool(seeded)
        for item in items:
            if (seed, item["id"]) in done:
                continue
            it = {**item, "original_route": route_for(item)}
            try:
                r = P.pipeline(store, it, COND)
            except Exception as e:
                r = {"seed": seed, "item_id": item["id"], "condition": COND, "status": "terminal_failure", "error_type": type(e).__name__, "error": str(e)}
            r["arm"] = args.arm
            r["intended_route"] = it["original_route"]
            r["executed_route"] = r.get("route")  # the route the v1 pipeline actually took
            if r.get("status") == "ok" and r["executed_route"] != r["intended_route"]:
                raise SystemExit(f"ABORT: item {item['id']} took route {r['executed_route']}, intended {r['intended_route']}")
            if seeded:
                cid = f"primary-s{seed}-i{item['id']}-{COND}-g"
                recs = store.records.get(cid, [])
                hits_before = getattr(store, "_hits_seen", 0)
                store._hits_seen = getattr(store, "draft_hits", 0)
                # consumed from the seeded store in this pipeline, and still the only record for this draft
                r["draft_seeded_hit"] = (store._hits_seen == hits_before + 1 and len(recs) == 1
                                         and recs[0].get("seeded_from") == SEED_TAG)
                if not r["draft_seeded_hit"]:
                    raise SystemExit(f"ABORT: draft for {cid} was not a cache hit of the stored draft")
            if r.get("status") != "ok":
                r.setdefault("final", None)  # terminal failure: logged as a missing pair, no final is fabricated
            P.append(results, r); done.add((seed, item["id"]))
            print(json.dumps({"arm": args.arm, "seed": seed, "item": item["id"], "route": it["original_route"], "status": r.get("status")}), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
