# Changes to PROTOCOL_R2_v2.md after registration (https://osf.io/8ktf7)

## Change 1 — E4 judge transport (recorded 2026-11-28, before any E4 judgment was collected)

**What changed.** The E4 panel judges are called through each provider's own API instead of the OpenAI-compatible gateway named in Section 6. This is an operational change. No E4 judgment, label or win rate had been requested or seen when it was made.

| Judge | Protocol (gateway model name) | Now (provider API, returned model identifier) |
|---|---|---|
| Claude | claude-opus-5 | api.anthropic.com (OpenAI-compatible endpoint), claude-opus-5 |
| Gemini | gemini-3-1-pro | generativelanguage.googleapis.com (OpenAI-compatible endpoint), gemini-3.1-pro-preview |
| Kimi | kimi-k3 | api.moonshot.ai, kimi-k3 |

**Unchanged.** r2_judge_e4.py and gen_judge.py: rubric, prompts, max_tokens 4,000, both presentation orders, a judge's label counts only if its two orders agree, the panel label needs at least two votes, identical outputs make no call, the plan order, the fail-closed and fallback rules, and the deadline. The wrapper r2_judge_e4_direct.py changes only the URL, the model identifier and the key of the three judges.

**Temperature.** On the providers' APIs, claude-opus-5 rejects any temperature ("temperature is deprecated for this model") and kimi-k3 accepts only temperature 1 (availability probes, 2026-11-28). For these two judges the parameter is omitted (provider default); Gemini keeps temperature 0. Whether the gateway applied temperature 0 in September cannot be established. The registered drift re-judge (Section 6, 50 September pairs) reports agreement between the September and the new panel labels and therefore covers the combined effect of this change and of time.

**Budget.** The gateway-credit calibration (Section 6) no longer applies. Each recorded call is debited a fixed estimate in US dollars: the list-price cost of a 95th-percentile September call of that judge on the same KoAlpaca outputs (mean input tokens, 95th-percentile output tokens). The cap is USD 80. Actual cost is computed from the logged token usage after judging. The rule that judging stops at an item boundary before the cap, and that the drift re-judge runs only if the estimate leaves room, is unchanged.

**Error handling.** Any HTTP error returned by a provider halts the run, which resumes from the cache, instead of being stored as an unresolved judge label. This prevents a balance or quota error from shrinking the panel on the pairs being judged; it does not change how valid responses are labelled.

**Rate limit.** The Moonshot account allows three kimi-k3 requests per minute. Kimi requests are spaced at least 21 seconds apart, and a rate-limit response is waited out and resent (at most five times); it is never stored as an answer. The one halt caused by this limit (2026-11-28 10:26 KST, logged in judge_failures.jsonl) was a transport event, not a judge failure, and does not trigger the fallback that drops a judge.

## Change 2 — E5 attempt ledger and account-balance refusals (recorded 2026-11-28, before any E5 result was computed or viewed)

**What happened.** The OpenAI account balance ran out during gpt-4.1 judging (2026-11-28 10:33 KST). The API answers such requests with HTTP 429 and the code "insufficient_quota". r2_judge_e5.py classed this as a rate-limit failure, used both registered attempts on each target, and moved on. Before the run was stopped, 29 targets of the secondary comparison d_vs_a were left without a verdict for this reason only. The primary comparison b_vs_c had been fully processed before the balance ran out.

**Change.** A refusal for insufficient balance is not a judge attempt. On resume, such ledger events are not counted toward the two attempts, and a new balance refusal halts the run instead of moving to the next target. Everything else is unchanged: two attempts per target for transport, rate-limit and parse failures; parse failures that used both attempts remain unresolved (11 targets so far); valid responses are binding. The registered copy of the script is kept as r2/e5/r2_judge_e5_registered_copy.py (SHA-256 7a332c6f8ea452440d67da773a86f0331a3b22f75b855a46fd1fe55521254050).

The Moonshot account moved to Tier1 on 2026-11-28 (about 11:00 KST) and the spacing was removed; the rate-limit wait-and-resend rule stays.

## Change 3 — E5 analysis: orders that used both attempts (recorded 2026-11-28, before any E5 test result or direction was viewed)

**What happened.** The frozen analysis script confirmatory_r2.py (SHA-256 ae29fb09260c60c4ba01b9ace8ef8567f29e0e7a2a958b46d42fa368a9894ae3) classed a pair as "unattempted" whenever one of its two orders had no verdict. It then reported the whole contrast as not tested. Only category counts were viewed: 12 gpt-4.1 pairs (b_vs_c 9, d_vs_a 2, b_vs_a 1) lacked a verdict in one or both orders. In every one of them, the missing order had used both registered attempts and both had failed to parse.

**Change.** The registered pair rule (Section 7 and r2_judge_e5.py) says that a disagreement, an "unable" label or a missing order stays unresolved and is never a tie. The analysis now applies that rule: an order whose target used both attempts without a valid response makes the pair unresolved, counted separately as "unresolved_attempts_exhausted". A pair with an order that was never attempted still makes the contrast not tested. Balance refusals are not attempts (Change 2). Unresolved pairs score 0 in the test and enter the registered bounds. The registered copy is kept as r2_analysis/out/confirmatory_r2_registered_copy.py.
