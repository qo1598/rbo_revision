# RBO second-revision experiments: preregistered protocol (version 2)

Registered: [OSF registration date and URL are added by the registry]. Prepared 2026-11-26.
Manuscript: "When Does Role-Based Orchestration Help Small Language Model Agents? A Case Study on Four Korean Tasks" (second major revision). Reviewer comment IDs (R3.x, R6.x, R7.x, R9.x) refer to the numbered second-round comments.

This protocol fixes every confirmatory test, every secondary analysis, the code, the analysis script, the item banks, the run order and the rules for missing data, judging and cutting work, before any output of the post-registration runs (Section 10) exists. Runs made before registration are listed in Section 9 with what was seen. The attached code and banks are identified by SHA-256 in SHA256SUMS and REFERENCED_DATA_SHA256.txt.

## Glossary
- **sLM**: small language model (here 2-8B parameters, run locally).
- **RBO**: role-based orchestration. Fixed roles in a fixed order: Planner (lists requirements from the prompt), Generator (writes the draft), Checker (checks the draft), Reviser (repairs failed requirements), Gate (accepts a repair only if the pass count rises and no previously passed check fails).
- **Main configuration**: Planner, Checker and Reviser Qwen3-8B; Generator A.X-4.0-Light ("A.X"). Written qwen8-ax7-qwen8-qwen8.
- **RBO v1-model configuration**: Planner Mi:dm-2.0-Mini, Generator A.X, Checker Mi:dm, Reviser HyperCLOVA-X-SEED-3B (midm2-ax7-midm2-hcx3).
- **v2**: the locked code that produced the reported results (rbo.py, rbo_qa.py, rbo_math.py).
- **v2.1**: the post-review variant (rbo21.py, rbo_qa21.py, built from v2 by make_v21.py). Checker verdicts count only if they are JSON booleans. If a reply cannot be parsed as a whole, complete items of the form {"n": k, "pass": true|false} are recovered (the first verdict per index is kept). An unknown verdict never counts as passed. Raw checker replies are stored. The gate is unchanged: a candidate is accepted if its number of passed checks rises and every check that had passed still passes. An unknown re-check therefore blocks acceptance only if it replaces a previous pass or prevents the count from rising. In QA, an extraction candidate whose code checks improve can be accepted while its sLM verdict is unknown.
- **RBO v1**: the earlier architecture with a complexity router and a Critiquer (run_protocol_primary.py).
- **Code check (tool check)**: a deterministic check of a specified property. QA: grounded = the normalised, space-stripped answer is contained in the normalised, space-stripped context; short = 1 to 40 characters (a check, not an output limit); non-refusal. IFEval-Ko: measured counts and string conditions. These checks do not establish correctness.
- **sLM check**: a judgment by the Checker model.
- **Draft, Final, Single**: the Generator's first answer, the system's final answer, and the answer of the Generator model used alone with the same prompt.
- **P1 (accounting identity)**: Acc(Final) - Acc(Single) = [Acc(Draft) - Acc(Single)] + [Acc(Final) - Acc(Draft)], where the second term (the *repair term*) equals (fixes - harms)/N.
- **P2' (design rationale, a hypothesis)**: models do not reliably detect their own errors without external feedback, so a controller that uses deterministic checks of specified properties is expected to repair more than one that relies on sLM checks.
- **SC-k**: self-consistency, the plurality answer among the nonempty answers of k samples (normalised; ties go to the earliest sample). **BoN-N**: best-of-N with a code selector.
- **EM**: exact match after normalisation.
- **Unseen by this project**: never run by this project before registration. The banks are public, so contamination of the models' training data is possible and is not excluded.

## 0. General rules
1. **Environment.** Ollama 0.40.18 with auto-update off and the model digests in R2_ENVIRONMENT_LOCK.json. Every runner and the queue check the version and the digests before any call and abort on a difference. Decoding is as in the locked runs (temperature 0, seed 0, num_ctx 8192) unless a section says otherwise.
2. **No reuse of stored September outputs as arms.** In the pinned environment the locked v2 code reproduced the reported IFEval-Ko accuracy (.822) with only 51/292 byte-identical outputs. Every arm is therefore generated in the pinned environment. Stored September outputs are used only as fixed inputs (E5 drafts) or for the drift check (E4). Arms generated in the pinned environment before registration are reused where Section 9 lists them.
3. **Sequential generation.** All local generation runs one job at a time from one queue (R2_QUEUE.txt, run by queue_daemon.py). Every local model-calling run holds an exclusive lock (gpu_lock.py). API judging does not use the GPU and runs in parallel. Reason: concurrent GPU jobs can change temperature-0 outputs. In two sequential repeats on 4 IFEval-Ko dev prompts (made before registration), plans, drafts and final outputs were byte-identical in 4/4.
4. **Missing data.**
   - Generation (v2, v2.1, SC, BoN, Self-Refine): the controller's actual final answer is scored. A failed call returns an empty string inside the controller, which handles it as it handles any empty reply. Every failed call is flagged. The failure sensitivity analysis excludes items with any failed call in either compared arm; calls shared by arms count for both.
   - RBO v1 (E5): the locked v1 semantics apply. A pipeline that ends in terminal failure has no final answer. Its pairs are recorded as missing and are never imputed.
   - Judging: failed, invalid, "unable" and order-inconsistent judgments make the pair unresolved. Unresolved is never a tie, is never broken by judge order, and is never imputed. Ties, byte-identical outputs, unresolved pairs and missing outputs are counted separately.
   - Bounds for every primary judged test: all unresolved judgments are assigned to one side, then to the other. E5 does this per seed before item scores are recomputed, only for pairs whose two outputs exist. For the E4 interaction, only the unresolved component of each item's score is varied over its feasible values. Identical outputs are fixed at 0.
   - A judged contrast with any pair not judged in both orders is reported as not tested (coverage and counts only, no p-value).
5. **Unit of inference.** One item per independent family: a title family for TyDi and KorQuAD-train (the two banks share no title family), a prompt for IFEval-Ko, an item for KoAlpaca and RBO v1. Seeds and presentation orders are aggregated within the item.
6. **Tests.**
   - Paired binary outcomes: exact McNemar (exact binomial test on discordant items).
   - Pairwise judgments: exact sign test over items with a nonzero score.
   - All tests are two-sided at alpha .05.
   - Intervals are marginal, not multiplicity-adjusted: Clopper-Pearson for proportions; item bootstrap for paired differences (10,000 resamples, seed 20261126, percentile; stratified by bank when two banks are pooled).
   - A directional prediction is supported only if the test rejects in the predicted direction. An unfavourable rejection is reported as such.
7. **Error control.** Error control is per family (Section 1). It is not study-wide. The single headline test is H1.
8. **Frozen analysis.** r2_analysis/confirmatory_r2.py (attached) computes every confirmatory test and every registered secondary test (Section 1), their intervals, bounds, coverage counts, the E1 sensitivities and P1 decompositions, and the E3 ratio labels. It requires exactly the planned items for each contrast; if a required output is absent, that contrast is reported as not tested. Descriptive analyses (Section 8 reruns and Table 6, the round-1 counterfactual, cost curves and wall times, per-arm diagnostics, trace analyses) are computed separately and labelled descriptive. Runners write a summary line to a queue log, which is not read before the analysis of that run is executed.
9. **Wording.** A nonsignificant result is reported as "no detectable difference", never as equivalence. Results on items used before by this project are labelled "not independent". Nothing run by the authors is called an external or independent replication.
10. **Changes.** Contingencies written in this protocol (cuts, judge fallbacks, technical fallbacks) are not amendments. Any other change is filed as a dated amendment before the affected output is generated. If that is impossible, it is logged with date and reason in DEVIATIONS_R2.md before the affected output is inspected, and is reported as a deviation.

## 1. Tests (overview)
Confirmatory: E1 on TyDi (H1-H4 with gatekeeping), E2b (P-b2, P-b3) and E3 on TyDi. Everything else is secondary or descriptive. It is reported whatever its direction and does not enter headline claims.

| Family | Tests | Multiplicity |
|---|---|---|
| E1 TyDi, stage 1 | H1 v2 vs single A.X; H2 v2 vs SC3 | Holm over 2 |
| E1 TyDi, stage 2 (only if H1 and H2 both reject favourably) | H3 v2.1 vs single A.X; H4 v2.1 vs SC3 | Holm over 2 |
| E2b (TyDi + KorQuAD-train pooled) | P-b2, P-b3 | Holm over 2 |
| E2b detection | P-b1 | alone |
| E3 TyDi | v2.1 vs SC-k* | alone |
| E1 KorQuAD-train (secondary) | same structure as E1 TyDi | same gatekeeping |
| E3 secondary | IFEval-Ko v2.1 vs BoN-N*; KorQuAD v2.1 vs SC-k* | Holm over 2 |
| E2a' (secondary) | tool_ext vs slm; tool_noext vs slm; tool_ext vs tool_noext | Holm over 3 |
| E4 | checking; interaction | Holm over 2 |
| E4 secondary | planning; overall | unadjusted |
| E5 | b vs c | alone |
| E5 secondary | d vs a; b vs a | Holm over 2 |
| Section 8 | reruns, Table 6, gate | unadjusted, descriptive |

## 2. E1: fresh QA bank (R6.5, R9.5; confirmatory)
**TyDi bank.**
- Source: TyDi QA GoldP, Korean rows of train and validation with at least one non-empty answer. That is 1,901 questions in 1,060 title families (NFKC-normalised, whitespace-collapsed titles).
- Excluded: 2 families whose title matches the manuscript's KorQuAD bank; 41 that match a KLUE-MRC title (train and validation; KLUE was used in this project's development); 3 whose selected question's context overlaps a context of the manuscript's KorQuAD bank. Overlap rule: a 50-character substring starting at any multiple of 25 characters of the NFKC-normalised, whitespace-removed context occurs anywhere in a reference context (normalised the same way), so every shared run of at least 74 characters is detected.
- Smoke set: 17 families with the lowest SHA-256(salt|"smoke"|family) are set aside for pipeline checks.
- Selection: from each of the remaining 997 families, the question with the lowest SHA-256(salt|id). Salt "rbo-r2-tydi-2026-11-26". N = 997.
- Hashes: bank SHA-256 5aa15353c6e0441ea22e32c5b51874f39ba54afca89ffc7b763a4edf045223ea (build_r2_banks.py, no model output used). The runners read the staged copy qa_banks/tydi/bank.jsonl with split file SPLIT_KORQUAD.json {"main": [0..996]}. run_r2.py checks both against R2_BANK_MANIFEST.json before any call.

**Prompts and scoring.** Identical to the manuscript's KorQuAD task: same instruction suffix, roles, checks and 40-character check (not tuned for TyDi). EM over gold aliases with the KorQuAD normalisation.

**Arms** (generated after registration):
- v2, main configuration.
- v2.1, main configuration: the tool arm of the E2b run (Section 3), which is the canonical v2.1 run.
- Single A.X.
- SC: 15 nested A.X samples (sample 0 greedy; samples 1-14 at temperature 0.7 with seeds 1-14). SC3 is computed from the first three samples.
- Descriptive references: single Qwen3-8B; single Qwen3-14B (R3.1); GPT-4o (gpt-4o-2024-11-20, temperature 0, same prompt, OpenAI API); Self-Refine with A.X (the manuscript's prompts, at most 2 rounds).

**Tests.**
- Stage 1: H1 EM(v2) vs EM(single A.X); H2 EM(v2) vs EM(SC3). Holm over 2.
- Stage 2 runs only if both stage-1 tests reject favourably: H3 v2.1 vs single A.X; H4 v2.1 vs SC3. Holm over 2. H3/H4 show whether the result holds under v2.1; they do not test equivalence of v2 and v2.1.
- Headline: H1. SC3 has three times the Generator samples. It is not matched on tokens; E3 is the budget comparison.

**Power** (exact McNemar, N = 997, alpha .025 at the first Holm step; discordance rate × win share among discordant items .60/.65/.70):

| Discordance | .60 | .65 | .70 |
|---|---|---|---|
| .06 | .21 | .49 | .79 |
| .09 | .33 | .70 | .94 |
| .12 | .45 | .84 | .98 |
| .15 | .55 | .92 | 1.00 |

These are planning scenarios. The true values are unknown.

**Sensitivity and descriptive analyses.**
- Results without the 46 items whose gold answers all exceed 40 characters.
- Results without items whose single A.X call logged at least 8,000 prompt tokens (a proxy for truncation; the longest context has 9,925 characters).
- Results without items with a failed call.
- Identity rate of single A.X vs SC sample 0 (the same greedy request).
- P1 decomposition for v2 and v2.1.
- v2.1 vs v2 identity rate and difference.
- Single Qwen3-14B, GPT-4o and Self-Refine vs v2.
- Round-1 no-gate counterfactual from the v2.1 traces.

**Secondary bank: KorQuAD 1.0 train** (unseen by this project; not independent of the benchmark whose dev set the manuscript used).
- Excluded: rows whose context exactly matches a context of the manuscript's KorQuAD bank (20 rows); titles of that bank (none overlap); every title matching a TyDi Korean title family (5,754 rows); rows whose context overlaps (same rule) the manuscript's KorQuAD bank or any TyDi bank or smoke context. In hash order, a family whose selected context overlaps an already selected one is skipped (1 family).
- 1,354 title families remain. 1,000 families are chosen by lowest SHA-256(salt|"family"|title), one question each by lowest SHA-256(salt|id). Salt "rbo-r2-korquad-train-2026-11-26".
- Bank SHA-256 62e2f3ecccbd6267b94cab401405b84111dce53fd5a9a6884e27806cfc5777be; staged as qa_banks/korquad_train.
- Arms: v2, v2.1 (the E2b tool arm), single A.X, SC3 (3 samples, same rule).
- Same tests and gatekeeping, labelled secondary. Its runs (C2) come second in the queue because E2b depends on them.
- Overlap audit (same rule; R2_BANK_MANIFEST.json): zero overlaps within the TyDi bank, the smoke set and the KorQuAD-train bank across title families, between the TyDi bank and the smoke set, between the two fresh banks, and between either fresh bank and the manuscript's KorQuAD bank.

## 3. E2b: tool-check vs sLM-check controllers on the same drafts (R9.1, R6.4; confirmatory)
**Design.** For each item of both fresh banks, the Planner and Generator run once (v2.1, main configuration). The same plan and draft go to three arms in one process (r2_qa_arms.py):
- **tool**: the v2.1 QA controller unchanged. Code checks run first. The sLM judgment runs only if all code checks pass; otherwise the draft is recorded as "sLM not called". A code-check failure leads to extraction repair; an sLM failure leads to re-answering. Gate as in v2.1.
- **slm**: the sLM judgment on every draft and candidate. Code checks are not used for flagging, repair or the gate. An sLM failure leads to re-answering. A candidate is accepted only if its verdict is True.
- **none**: the draft.
Code-check results are recorded for every answer in every arm, for analysis only. The two repair arms make their own checker calls. Smoke test (17 TyDi smoke items): the tool arm's final equalled a separate v2.1 run's final in 17/17.

**What is tested (stated).** The arms are two controller bundles. They differ in the checks used for flagging, in the extraction route, and in the acceptance rule. E2b compares these bundles. It does not isolate the effect of verification alone in QA, and P-b1/P-b3 together do not establish mediation.

**Predictions** (written before results; pooled over both banks with per-bank results reported; endpoints from confirmatory_r2.py e2b):
- **P-b1 (detection).** Over all drafts, compare two classifiers. The code-check classifier flags a draft if any code check fails. The sLM classifier flags a draft if the slm arm's verdict on it is False; an unknown verdict = no flag, counted. A flag is correct if it equals "draft EM = 0". Exact McNemar on correct/incorrect status per draft. Confusion matrices, precision and recall are reported with explicit denominators. A nonsignificant P-b1 is not evidence of equal detection.
- **P-b2 (repair, tool).** EM(tool final) > EM(draft). Exact McNemar.
- **P-b3 (tool vs sLM controller).** EM(tool final) > EM(slm final). Exact McNemar.
- The repair term of the slm arm is reported two-sided.

**Power.** Sign-test power (favourable direction, alpha .05) by the number of discordant items, at win shares .60/.65/.70:

| Discordant items | .60 | .65 | .70 |
|---|---|---|---|
| 40 | .21 | .44 | .70 |
| 80 | .37 | .72 | .94 |
| 150 | .66 | .96 | 1.00 |

On the manuscript's KorQuAD data, the v2.1 tool arm changed 38 of 900 drafts (24 wrong to right, 0 right to wrong). This is a planning scenario, not evidence about the fresh banks. P-b3 may have low power.

**Reading P2'.**

| P-b1 | P-b3 | Reading |
|---|---|---|
| code classifier more often correct | supported | consistent with P2' |
| code classifier more often correct | not supported | better detection without a detectable repair benefit; does not support P2' |
| no detectable difference, or sLM better | supported | the controller difference is not shown to come from detection |
| no detectable difference, or sLM better | not supported | P2' not supported in this setting |

**Reported for every arm:** unknown-verdict rate, flag rate, fixes, harms, repair term, failed calls, and any residual if the P1 identity does not close. The design-rationale section of the paper is not rewritten after the results.

## 4. E2a': repair arms on IFEval-Ko (R9.1, R9.3; secondary, items seen before)
Design (r2_ifeval_arms.py):
- For each of the 292 IFEval-Ko confirmation prompts, the v2.1 controller (main configuration) runs three arms in this order on one shared-request store (r2_replay.py).
- Every byte-identical request is made once and replayed, failures included. The Planner call and the draft are therefore shared by construction.
- The arms differ only as follows:
  - **tool_ext**: variant T2 (tool-measured requirements; the Extender continues "at least N words/sentences" shortfalls; other failures regenerate with the regeneration prompt);
  - **tool_noext**: T2 with the Extender switched off, so every failure regenerates with the same regeneration prompt;
  - **slm**: variant L2 (every requirement judged by the Checker; no Extender; the same regeneration prompt).

Endpoint: prompt-level strict accuracy (official IFEval-Ko scorer). Contrasts:
- tool_ext vs slm (prediction tool_ext > slm);
- tool_noext vs slm (tools without the Extender);
- tool_ext vs tool_noext (the Extender).
All are exact McNemar with Holm over 3, and secondary. Table 5 of the manuscript already shows the direction on these prompts, so the result is not independent.

## 5. E3: budget comparison (R7.5, R9.4)
**Budget** = mean logged tokens per item (prompt plus output) over every call of a method, including planner calls. A missing token count is taken as 0 and counted. Counts come from each model's tokenizer; the RBO arms mix Qwen3 and A.X tokenizers. Logged tokens are a practical proxy, not a common compute measure. Wall time is reported for every contrast. FLOPs are not matched.

**Selection rule** (fixed). k* and N* are chosen on calibration items that are disjoint from every test item, from token logs only; no correctness field is read:
- TyDi: the 17 smoke items (E2b and SC15 runs on the smoke bank).
- KorQuAD: the 50 dev items (v2.1 dev run and an SC15 dev run).
- IFEval-Ko: the first 10 dev prompts by key (v2.1 dev run and a BoN dev run).

k* is the smallest k in 1..15 whose mean SC tokens per calibration item are at least the mean v2.1 tokens per calibration item (TyDi: E2b shared calls plus tool-arm calls). N* follows the same rule, with N ≤ 10. If no k (N) reaches the target, the cap is used. The calibration runs were made before registration, and the resulting constants are registered in E3_CALIBRATION.json (attached): k* = 4 for TyDi (calibration tokens per item: RBO 717, SC-4 736), N* = 5 for IFEval-Ko (RBO 2,684, BoN-5 2,808) and k* = 4 for KorQuAD (RBO 1,156, SC-4 1,232). The test analysis uses these constants.

On the test items, the realised ratio r = comparator tokens / RBO tokens is reported and labels the result:
- r < 1.0: "under budget";
- 1.0 ≤ r ≤ 1.25: "at matched logged-token budget";
- r > 1.25: "comparator with r times the logged-token budget".

Missing prompt or output token fields are counted, including those of shared calls.

**Contrasts.**
- **TyDi (confirmatory):** v2.1 vs SC-k*. Exact McNemar.
- **IFEval-Ko (secondary):** v2.1 (the pre-registration rerun of the main configuration) vs BoN-N* (r2_bon.py).
  - One A.X Planner call with the v2.1 planner prompt and quote guard.
  - Ten A.X samples with the RBO generator prompt: sample 0 greedy, samples 1-9 at temperature 0.7 with seeds 1-9.
  - Selector: code only. The sample with the most tool-measured requirements passed; ties go to the earliest sample. Failed samples are empty strings.
  - N* uses the same rule (N ≤ 10).
- **KorQuAD (secondary):** v2.1 rerun vs SC-k* from the pre-registration SC15 run.
- The two secondary contrasts use Holm over 2.

**Descriptive.**
- Accuracy-cost curves (k = 1..15, N = 1..10).
- Self-Refine with A.X on TyDi on the same plane. It is unmatched: its round limit could serve as a budget knob but is not varied.
- Latency is discussed as a separate constraint.

## 6. E4: KoAlpaca planning and checking 2x2 (R7.6)
**Cells** (350 KoAlpaca items, pinned environment):
- **G**: single A.X.
- **P+G**: the draft step of each v2.1 RBO trace.
- **P+G+CR**: v2.1 RBO (T2).
- **G+CR** (after registration; r2_koalpaca_gcr.py): the same controller, except that the drafting Generator does not see the requirement list. Its draft is the G output replayed, so G and G+CR share the draft as P+G and P+G+CR do. The Planner's list is still used by the Checker, the regeneration prompt and the Extender (disclosed). E4 isolates the first exposure of the plan to the Generator, not every use of the Planner.

G and P+G+CR were generated before registration and were neither judged nor viewed. A missing draft, a missing row or a duplicate row aborts before any call. Cell file hashes are recorded before the first call and checked on every resume.

**Judges.** The manuscript's panel, with gen_judge.py unchanged: claude-opus-5, gemini-3-1-pro and kimi-k3 through the same OpenAI-compatible gateway, temperature 0, both presentation orders.
- A judge's label counts only if its two orders agree.
- The panel label needs at least 2 votes; otherwise the pair is unresolved.
- Outputs identical after whitespace stripping make no call.
- The study uses a fresh judgment cache, so September judgments are not reused.

**Order** (fixed; r2_judge_e4.py):
1. Primary block. Items in order of SHA-256("rbo-r2-e4|primary|<row>"). For each item, the checking pair (G+CR vs G), then the interaction pair (P+G+CR vs P+G).
2. Planning (P+G vs G).
3. Overall (P+G+CR vs G). Steps 2 and 3 take items in order of SHA-256("rbo-r2-e4|<contrast>|<row>").
4. Drift re-judge in a separate cache: the first 50 non-identical September pairs (RBO vs single A.X) by SHA-256 order.

No win rate is computed until judging has ended.

**Budget.**
- Cap: 7.0 million gateway credits, an estimate (the hard limit is the account balance).
- Every recorded call, including calibration and retried calls, is debited at an estimated rate per call.
- The rates start at the September estimates and are replaced after a 20-call calibration, which may change only these rates, never the order or the scope.
- Deadline (2026-12-30 23:59:59 KST), calibration count and cap are checked before every outbound judge request. Judging also stops at an item boundary when the estimate plus the next item's worst case would exceed the cap. A pair interrupted by a stop stays unjudged. Pairs not judged are missing and are counted.
- Calibration rule: the gateway balance is read before and after the calibration. With D = balance drop and E = Σ_j (calls_j × September estimate_j), each judge's rate becomes its September estimate × D / E.
- The drift re-judge runs last and only if the estimate leaves room under the cap. It is optional.
- Coverage expected from the estimates: a pair costs about 11,800 credits (6 calls). In the checking and interaction contrasts, only items whose revision changed the output need calls, because the other pairs are identical; in the manuscript's run 342 of 350 RBO outputs were unrevised. The primary block is therefore expected to be small and judged first. The whole plan is estimated at 5.1-5.5 million credits. If the primary block cannot be completed, E4 is reported as incomplete with its coverage. Because few items are revised, the checking and interaction tests may have very few nonzero items; this is stated with the result.

**Tests** (confirmatory_r2.py e4).
- Item score for a contrast: +1 if the panel prefers the first cell, -1 if the second, 0 for a tie or identical outputs. Unresolved = missing.
- Checking effect: sign test over nonzero scores.
- Interaction: for items resolved in both contrasts, d = score(P+G+CR vs P+G) - score(G+CR vs G). Sign test over d != 0. This is a difference in pairwise preference scores, not an interaction on a common quality scale.
- Holm over checking and interaction.
- Planning and overall: secondary and unadjusted. Planning is not independent, because its direction was reported in the manuscript.
- Mean output length (characters) is reported for every cell.

**Drift.** Agreement between the September panel label (from the September cache, lookup only) and the new label, on pairs resolved in both, with a Clopper-Pearson interval. Agreement below .80 is reported as material drift. Nothing is gated on it.

**Panel fallback (registered).**
- If a judge fails closed (HTTP 401/402/403/429 after retries), the trigger is logged and judging continues with the two remaining judges, which must both agree. Orders not yet requested from the surviving judges are completed within the same cap and deadline.
- The analysis rescores every pair from the surviving judges' stored labels. This is reported as a deviation.
- If a second judge fails, judging stops and the remaining pairs are missing.
- If the primary block is incomplete when judging ends, checking and interaction are reported as not tested, with their coverage and bounds.
- A judge is never changed after any of its judgments has been seen.

## 7. E5: RBO v1 Critiquer with a lowered routing threshold (R6.1)
**Inputs.**
- The stored RBO v1 Generator drafts D0 of condition rbo_original_semantics are copied into each arm's call store and validated before the run: 336 items × 3 seeds; the 14 pilot items of the 350 bank are excluded, as in the reported v1 analysis.
- A Generator call that is not answered from the seeded store is forbidden (the run aborts). After each pipeline, the draft's only record must be the seeded record. The executed route of every pipeline is recorded and must equal the arm's route.
- v1 decoding as in the v1 primary run: temperature 0.7, seeds 1701-1703, v1 token ceilings. The v1 code is unchanged; r2_e5_v1.py changes only the route.

**Arms.**
- (a) Original routing (complexity score >= 1 -> Complex; 21 of 336 items). Seed 1701.
- (d) Threshold one integer step lower (score >= 0 -> Complex; 237 of 336 items). The step was fixed from the stored scores without outcomes: scores are integers, and 216 items score 0. Seed 1701.
- (b) Every item forced onto the Complex path with the real Critiquer. Seeds 1701-1703.
- (c) Every item forced onto the Complex path with an empty critique "[]", so the Critiquer is not called. Seeds 1701-1703.
A pipeline that ends in terminal failure is logged with no final answer and the run continues.

**Smoke test (passed 2026-11-26, before registration).** Arms b and c ran on pilot items: in c the Critiquer was not called and revise/retry still ran; in b the Critiquer was called; all records had status ok. E5 follows the general cut rule of Section 10. If an arm is incomplete, every contrast that uses it is reported as not tested, with coverage and bounds, and the Critiquer is de-emphasised in the text.

**Judges.**
- Primary: the judge of the reported v1 analysis, gpt-4.1-2025-04-14, with temperature 0, at most 300 output tokens and a strict JSON schema. The rubric, schema and validator are imported byte-identically from the v1 mechanism judge (r2_judge_e5.py). Both presentation orders are judged. A pair is resolved only if both mapped labels agree and neither is "unable".
- Sensitivity: gpt-6-luna with the same rubric and schema. The model accepts only its default temperature (1), so it runs with reasoning_effort "medium" and max_completion_tokens 4,000 (probed 2026-11-26).
- Attempts: at most 2 per target, retried only on transport, rate-limit or parse failures (including malformed envelopes). No attempt starts after 2026-12-30 23:59:59 KST.
- An availability probe with a synthetic non-study prompt is logged before judging.
- Judging starts when E5 generation ends. Missing outputs are recorded in a final pass after generation has ended; a valid pair of labels always takes precedence over a missing-output record.

**Fallback.** If gpt-4.1 has a configuration failure (for example, the model is withdrawn) before all E5 pairs are judged, the halt is recorded in its ledger, the gpt-4.1 run is not resumed, and the primary analysis uses gpt-6-luna for every pair (the analysis selects the judge from the recorded halt). The partial gpt-4.1 labels are reported as partial and descriptive. Labels from the two judges are never mixed.

**Tests** (confirmatory_r2.py e5).
- **Primary b vs c.** Item score = (seeds where b wins) - (seeds where c wins) over resolved seeds. Exact sign test over items with a nonzero score. Also reported for the 216 items with score 0 that arm d newly routes to Complex.
- **Secondary d vs a and b vs a** (seed 1701; item score +1/0/-1). Holm over 2. Both change the routing bundle (which items take the Complex path with its revise/retry steps), not only the critique (stated).
- Null wording: "no detectable benefit of the critique".

**Cost.** Up to 1,680 pairs × 2 orders = 3,360 targets, and at most 6,720 attempts per judge, plus probes. Identical outputs make no call. Estimated at $9-12 for gpt-4.1 and under $2 for gpt-6-luna, from list prices ($2/$8 and $0.10/$0.50 per million tokens).

## 8. Reruns, Table 6, the gate, and trace analyses (R9.2, R9.7, R6.6, R7.3, R9.3, R7.2, R7.7, R7.9, R7.10)
**Reruns** (pre-registration, Section 9; labelled post-review):
- v2.1 and v2 reruns of the main configuration on IFEval-Ko (292) and KorQuAD (900);
- v2.1 reruns of the RBO v1-model configuration and of the homogeneous Mi:dm, HyperCLOVA, EXAONE-2.4B, A.X, EXAONE-7.8B, Qwen3-8B, Qwen3-4B and Qwen3-1.7B configurations on IFEval-Ko, with same-environment single-model baselines.

Per run we report non-boolean verdicts, partial parses with a known failure, unknown verdicts in the re-check, and items whose final output changed.

Comparisons (exact McNemar, unadjusted, descriptive):
- "v2.1 bundle vs v2 in the pinned environment" (v2.1 rerun vs v2 rerun);
- "locked-to-rerun difference" (v2 rerun vs the September result);
- Table 6: each homogeneous v2.1 configuration vs its same-environment single baseline (orchestration effect), with the locked v2 value shown for reference.

Separate reruns do not isolate the cause of a difference; they estimate the patch bundle. A difference is called material if p < .05 or |difference| ≥ 1.0 percentage point.

**Gate.**
- r2_gate_arms.py runs the gated v2.1 controller and the gate-off controller (rbo21_gateoff.py: every candidate accepted, round 2 still runs) for each IFEval-Ko confirmation prompt, using the RBO v1-model configuration.
- Both run on one shared-request store, so plan, draft, checks and the first candidate with its check are shared, and the arms diverge only after the first gate decision.
- Exact McNemar, unadjusted, no predicted direction. We report fixes, harms and acceptance changes.
- A round-1 counterfactual is computed from every v2.1 trace: accept the round-1 candidate, compared with the gated state after round 1.
- A gate benefit may be stated only for this configuration and only if the gate-off arm is worse at p < .05. Otherwise the paper states that no gate benefit was detected. The gate is not listed as a contribution either way.
- Algorithm 1 in the paper is updated to the v2.1 semantics in the glossary.

**Trace analyses** (descriptive, post hoc labelled):
- **HRM8K (R7.2, R7.10).** A pre-registration rerun of the main configuration stores full solutions, checker programs and revisions (r2_math_trace.py).
  - Program-value categories per item: matches gold; differs from gold; no value (error, timeout, disallowed code, no answer variable).
  - Denominators: items with a program call, and all items.
  - A right-to-wrong change is attributed to the program if the accepted revision adopted the program value.
  - Cases: the item with the lowest SHA-256 of its id in each outcome cell (draft right/wrong × final right/wrong), shown in full, with matched QA cases chosen by the same rule.
- **Selective activation (R7.9, simulation).**
  - QA trigger: if all code checks pass on the draft, the draft is final (sLM judgment and repair skipped). Otherwise the existing v2.1 trace is followed.
  - IFEval-Ko trigger: checking and repair only if the Planner produced at least one tool-measured requirement; otherwise the draft is final.
  - Tokens are those of the calls on the followed trace path.
  - Simulated from v2.1 traces on the manuscript's banks, with TyDi E2b traces as held-out evaluation. Labelled simulated, not measured deployment latency.
- **Human vs panel disagreement (R7.7)** on the 35 R1 pairs.
  - Features: length ratio (characters) and the reason categories the raters marked for their decisive choices (recorded during rating, before any panel comparison). No new model calls are made.
  - Unresolved human or panel labels are a separate category.
  - No claim of judge bias is made.

## 9. Runs before registration (not confirmatory) and what was seen
| Run (pinned environment) | Generated | Results computed / viewed before registration |
|---|---|---|
| IFEval-Ko v2.1 main configuration | yes | viewed: accuracy .822; parser-event counts |
| IFEval-Ko v2 rerun, main configuration | yes | viewed: accuracy .822; 51/292 identical outputs |
| KorQuAD v2.1 main configuration | yes | viewed: EM .772 vs locked .762 (13 up, 4 down) |
| KorQuAD v2 rerun, main configuration | yes | runner summary line logged, not viewed; viewed only in the Section 8 analysis |
| IFEval-Ko v2.1: v1-model, Mi:dm, HyperCLOVA, EXAONE-2.4B, A.X, EXAONE-7.8B, Qwen3-8B/4B/1.7B; single baselines | yes | runner summary lines logged, not viewed |
| KorQuAD single A.X and SC15; IFEval-Ko single A.X | yes | runner summary lines logged, not viewed |
| E3 calibration runs and dry run of the C1 commands on the 17 TyDi smoke items (E2b, v2, single A.X, SC15); KorQuAD dev SC15; IFEval-Ko BoN on 10 dev prompts | yes | token counts used for k* and N*; the frozen analysis was executed on the dry-run outputs to check file names and schemas (smoke items only) |
| KoAlpaca G (single A.X) and v2.1 RBO (cells G, P+G, P+G+CR) | yes | not judged, not viewed |
| Single Qwen3-14B on IFEval-Ko, KorQuAD, HRM8K; HRM8K single A.X; HRM8K trace rerun | yes | runner summary lines logged, not viewed |
| Smoke and determinism checks: 17 TyDi smoke items, IFEval-Ko dev prompts, HRM8K dev, RBO v1 pilot items | yes | viewed (code paths only; none of these items is in any test) |
| TyDi bank, KorQuAD-train bank | no item run | no |

**Section 8 analyses computed before registration** (from the pre-registration v2.1 traces of the main configuration; descriptive, labelled post hoc; this protocol fixes only how they are reported):
- Gate round-1 counterfactual: IFEval-Ko .822 gated vs .822 accept-round-1 (4 vs 4 discordant, p = 1.0); KorQuAD .770 vs .763 (8 vs 2, p = .11).
- Selective activation on the manuscript banks: KorQuAD .761 vs .772 full at 47% of the tokens; IFEval-Ko .825 vs .822 full at 90% of the tokens. The TyDi held-out evaluation has not been computed.
- Human vs panel disagreement (R7.7): 23 of 35 pairs resolved by both, 13 agree and 10 disagree.

Pre-registration arms that registered contrasts reuse:
- E3 secondary: IFEval-Ko and KorQuAD v2.1 reruns, KorQuAD SC15.
- E4: cells G, P+G, P+G+CR.
- Section 8: all reruns.

**Disclosures.**
- The fresh bank was switched from KLUE-MRC to TyDi QA because KLUE had been used in this project's development.
- The 98% identical-output threshold for reusing stored outputs was set after one rerun had shown 96.9% identity.
- v2.1 was written after the reviewers' comments and after inspecting IFEval-Ko and KorQuAD traces.
- GPT-4o may have seen TyDi QA in training. The snapshot is pinned.

## 10. Order, schedule and cut rule
**Generation order** (the registered block of R2_QUEUE.txt, SHA-256 in PHASE_C_QUEUE_SHA256.txt; queue_daemon.py refuses to run the block if its hash differs):
1. C1 TyDi confirmatory inputs: E2b/v2.1, v2, single A.X, SC15.
2. C2 KorQuAD-train: E2b/v2.1, v2, single A.X, SC3.
3. C3 E5: arms a, d, b, c.
4. C4 E4 G+CR.
5. C5 gate comparison.
6. C6 E2a'.
7. C7 TyDi references: single Qwen3-8B, Self-Refine, single Qwen3-14B, GPT-4o.
8. C8 BoN.

**Rules.**
- The queue starts the block only after a registration file exists that contains the registered block hash.
- Every local model-calling run holds an exclusive operating-system lock (gpu_lock.py), so a second local run cannot start while one is running.
- A failed job is resumed from its journal, up to 3 attempts in total.
- No job of the block starts after 2026-12-20 23:59:59 KST. The daemon records such jobs as CUT, and the cut is logged in DEVIATIONS_R2.md before any affected output is inspected.
- A started job is completed.
- A contrast whose required arm is incomplete is reported as "not tested". It is never analysed on a completed prefix.
- Judging order: E5 when its generation ends; E4 when C4 ends. No judge attempt starts after 2026-12-30 23:59:59 KST.

Estimated GPU time is about 65 hours. This estimate is unverified; measured times are reported.

## 11. Results-to-claims rules
For each test, four outcomes are distinguished: favourable rejection, unfavourable rejection, nonrejection, and not tested.

| Test | Favourable rejection | Unfavourable rejection | Nonrejection | Not tested |
|---|---|---|---|---|
| H1 | "On an unseen Korean QA bank, RBO v2 improved EM over its single generator" (effect, CI) | "RBO v2 was worse than its single generator on the fresh bank" | "No detectable difference from the single generator; the KorQuAD gain was not replicated" | reported as not tested |
| H2 | the same against SC3 (more samples, not matched tokens) | as left | as left | as left |
| H3/H4 | the result holds under v2.1 | v2.1 worse | not shown under v2.1 | stage-1 gate not passed |
| E3 TyDi | "at matched logged-token budget" only if 1.0 ≤ r ≤ 1.25; otherwise the ratio label of Section 5 | as observed, with the ratio label | "no detectable advantage" with the ratio label | as left |
| P-b1/P-b2/P-b3 | see the P2' table; P2' is at most "consistent with the results" | reported plainly | reported plainly | as left |
| E1 KorQuAD-train, E2a', E3 secondary, E4, E5, Section 8 | secondary wording, never headline | reported plainly | reported plainly | as left |

Secondary results do not enter headline claims. No single secondary test makes the gate a contribution.

**Outside this protocol.** No new human evaluation is run, because no additional raters are available. The request to expand the DeepSeek human evaluation (R6.2) is therefore not fulfilled. The paper states this, removes human-corroboration claims, and reports the 35-pair human result as inconclusive.
