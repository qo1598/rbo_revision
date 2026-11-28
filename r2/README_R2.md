# Second-revision additions (R2)

This folder adds the material of the second revision to the reproducibility package.

- `protocol/`: the protocol registered on OSF (https://osf.io/8ktf7), the amendment and deviations recorded after registration (`PROTOCOL_R2_v2_CHANGES.md`), the bank manifest, and the item lists of the TyDi QA and KorQuAD-train banks. Passages are not redistributed; `code/experiments/r2/build_r2_banks.py` rebuilds the banks from the public sources.
- `code/`: the RBO pipeline (`rbo_v3/`; `rbo21.py` and `rbo_qa21.py` implement the typed-parser controller), the run, replay and judge scripts.
- `runs_r2/`: outputs of every pinned run with per-call traces (role, model, tokens, seconds) and the checker's raw replies.
- `e5/`: judge ledgers of the critiquer test (`registered_copy` files are the scripts as registered).
- `analysis/`: analysis scripts and every output used in the paper (`analysis/out/*.json`); `confirmatory_r2.py` is the frozen analysis (registered copy: `analysis/out/confirmatory_r2_registered_copy.py`); rule-selected trace cases in `*_trace_cases_r2.md` (Korean source text).
- `MANIFEST_R2.json`: SHA-256 of every file.

Names: the paper's "RBO" is `v21`/`rbo21` in file names; "RBO with the original parser" is `v2`/`rbo`; the "earlier design" is `v1`.
