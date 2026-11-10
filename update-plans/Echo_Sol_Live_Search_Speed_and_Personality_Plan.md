# Echo: live search speed, personality, and context unloading

Handoff to Sol • November 10, 2026

## Latest user direction — takes priority

Online searches are the main speed problem. Local answers are fast enough. Searched answers also lose adherence to the saved personality. Focus changes and measurements on the real SearXNG → page retrieval → Echo answer path. Include context unloading speeds in the tests.

This handoff is planning only. Do not start tests, benchmarks, services, model calls, downloads, or implementation until Dash switches the model to Sol. Writing this document is the only authorized action for this turn. After that switch, continue the previously authorized diagnosis and reversible fixes without asking Dash to run commands manually.

Keep context at **4096**, preserve the full latest saved personality, chats, preferences, voice assets, and original `echo` model. Make backups before edits. Use a separate test database and synthetic conversation content. Ask before paid services or large model downloads. Do not optimize local arithmetic or pursue smaller models as the first response to this issue.

## Evidence already available and its limits

Read the earlier memory/model plan and these bundles before implementation:

- `update-plans/Echo_Sol_Next_Steps_Memory_and_Model_Plan.md`
- `benchmark-results/20261110-201442-v2/DIAGNOSIS.md`, `REPORT.md`, `runs.jsonl`, `memory.jsonl`, `runtime-counters.log`, and `lifecycle.json`
- `benchmark-results/20261110-202040-v2/REPORT.md` and `runs.jsonl`
- `benchmark-results/DIAGNOSTIC_V2.md`

The controlled run measured median first text of 0.44 seconds for arithmetic, 1.15 seconds for fixed synthetic evidence, and 1.96 seconds for sequential conversation. Switch and isolated personality-edit requests took about 9.2 seconds. These are not online-search latency measurements: neither SearXNG nor public page fetching ran. The 1.15-second figure must never be presented as live search speed.

The current model is Ollama 0.40.15, MLX, 27.8B NVFP4, `echo`, with context explicitly set to 4096. Runtime residency reached roughly 25 GiB after the long test. It fell to roughly 16.9 GiB after unload/reload and 17.3 GiB after one short answer. Those snapshots establish release of retained state, but the earlier lifecycle script did not establish complete context/model unloading duration or time until memory settled. System swap traffic was substantial and cannot be attributed exclusively to Echo.

The short normal-sampling arithmetic failures are recorded, but Dash says local speed is satisfactory. Do not let that side issue displace live-search work. No replacement model or runtime has passed the required quality evaluation.

## Stage 1 — trace the real path before changing behavior

Inspect `backend/im/providers/search.py`, `search_policy.py`, `retrieval_router.py`, `context.py`, `app.py`, the frontend streaming/display path, SearXNG configuration, and existing `scripts/search_probe.py` diagnostics. Confirm which components the running app actually uses. Use its real retrieval provider in the live benchmark; do not substitute the synthetic Evidence class.

Read the latest saved personality and enabled preferences locally. Derive a private review checklist from the actual instructions: tone, casing, directness, length, recommendation count, closing questions, and any other explicit constraints. Do not export the full personality or private chats into a report or online query. Save its hash so comparisons prove the same personality was used.

Trace each request from submission to rendered answer. Record, with a single case ID and monotonic timestamps:

1. Routing/standalone-query construction, including the actual public query and whether routing made a model call.
2. SearXNG HTTP start/end, status, result count, engine errors/timeouts where available, and selected results.
3. Each selected page fetch: start/end, redirect/timeout/failure, snippet fallback, extraction duration, and usable excerpt size. Identify sequential versus concurrent work.
4. Evidence selection and prompt construction, estimated evidence/history/system sizes, omitted turns, request fingerprint, and retained source identifiers.
5. Ollama request start, load/prefill/generation timings, actual cached-token fields, finish reason, token count, thinking/filter events, and the visible answer.
6. First useful visible answer text and completed answer as seen by the app. Status text such as “searching” does not count as an answer. Capture backend emission and frontend receipt/render timing where feasible.

Report end-to-end first-answer latency, retrieval latency, post-retrieval first-answer latency, and completion separately. Stages may overlap: do not sum overlapping durations. Keep cold loads, first changed evidence, repeat searches, new searches, follow-ups, and cache rebuilds visible. Preserve failures and slow cases rather than dropping them as warmups.

## Stage 2 — establish a live SearXNG baseline and review personality

Use public, non-private questions covering Dash's known beer/brewery, denim, weather, and car regressions. Use roughly 20–30 distinct questions, plus a smaller repeat set and multi-turn follow-ups. Use explicit test locations, dates, model years, and constraints; never derive public queries from private memories. Include explicit searches, grounded recommendations, multiple requested facts, ambiguous references, correction handling, and “what did you recommend?” follow-ups.

Run through the application answer path with the real local SearXNG service and normal model sampling first. Keep speech excluded for text diagnosis, then run a representative subset with the normal stack and voice enabled, timing those separately. Leave normal browser/Docker use intact for the realistic baseline. Avoid concurrent benchmark generation or unrelated model calls.

For every searched answer, save the query, returned/used sources, supplied excerpts, retrieval status, actual answer, and timing. Inspect every answer for both evidence support and the saved personality. A short answer or valid citation alone is not a pass. Specifically flag generic report-style prose, extra recommendations, unwanted questions, invented addresses/hours/products, unsupported consensus, citation mismatch, and false claims that browsing is unavailable.

Capture enough evidence to reproduce failures locally. Replay a captured evidence packet through the same synthesis path to isolate personality/prefill effects from changing live search results. Label replay timings clearly; retain the actual live retrieval timing for the original case.

Also exercise no results, snippets only, conflicting facts, slow/unreachable pages, missing requested specifics, and retrieved prompt injection. Real live cases and deterministic fault-injection/replay cases must be labeled separately. Do not pretend an injected timeout was an observed SearXNG failure.

## Stage 3 — fix measured retrieval bottlenecks first

Choose changes from the trace, one reversible change at a time:

- Remove unnecessary router/model round trips only if they actually occur. Preserve correct query construction, compound questions, and supported follow-up entities.
- If SearXNG engines dominate tail latency, inspect the installed configuration and engine diagnostics. Trial a bounded relevant engine set or supported timeouts, measuring useful-result coverage as well as speed. Do not blindly shorten all deadlines.
- If page enrichment dominates, test bounded concurrent fetching, a small relevant source set, cancellation/deadlines, and connection reuse. Preserve SSRF protections, redirect validation, evidence provenance, and snippet status. The first completed page is not necessarily adequate evidence.
- Avoid waiting for pages that add nothing to the requested facts. Use snippets when they suffice, with appropriate limitations; require fuller support for details snippets do not establish. Never supply an unsupported early factual answer while enrichment continues.
- If proposing retrieval caching, define keys, TTLs, freshness rules and invalidation. Weather/current hours/availability need different treatment from stable background material. Measure cache-hit and genuinely new-query paths separately; do not pass a repeat-query result off as general search performance.
- If prompt rebuilding dominates after retrieval, preserve the stable personality/system prefix, deterministic evidence ordering, and exact prior application packets. Bound evidence to relevant material without deleting useful facts or shortening the saved personality. Use real provider cache counts and prefill timings to verify benefit.

Check whether current timeout structure discards usable search snippets when optional page fetching fails. Preserve usable evidence and expose accurate partial/failed states. Keep cancellation responsive across retrieval and generation.

## Stage 4 — repair personality adherence in searched answers

Compare direct, captured-evidence replay, and live-search responses using the exact same saved personality. Inspect the assembled messages locally to locate any conflicting application instructions, duplicated rules, source-report templates, tool protocol, or evidence placement that changes the voice.

Correct application-owned instructions and message construction first. The saved personality should govern presentation; retrieval supplies facts and grounding constraints. Keep uncertainty and citations compatible with the user's voice. Do not rewrite the personality, cut its content, remove grounding rules, or lower the output cap to create an apparent improvement.

Use captured evidence to compare each candidate change against the baseline on identical inputs. Include everyday recommendation answers and deliberately incomplete/conflicting evidence. Check both personality and factual support; faster or more stylish hallucinations fail.

Only test sampling changes as an explicit secondary experiment if the evidence points there. Record requested/effective settings where observable and retain a normal-sampling baseline. Do not change production sampling based only on earlier arithmetic tests.

For referential follow-ups and archived recommendations, resolve entities from source-backed recommendation records with provenance, not an unsupported assistant sentence. Distinguish assistant recommendations from user facts in memory. Test the exact “what brewery did you recommend?” case after retirement and verify a follow-up hours query targets the supported venue. Clarify genuinely unresolved references rather than guessing.

## Stage 5 — measure context and model unloading speed explicitly

Treat the following as distinct operations; they do not necessarily release the same memory:

| Operation | What to measure |
|---|---|
| History retirement within a 4096 conversation | Application trim/build time, omitted turns, provider cached tokens, prefill, first answer, completion and recall immediately before/after retirement |
| Switch conversation / clear active conversation / edit isolated personality | UI acknowledgement, new prompt preparation, provider rebuild, first grounded searched answer; verify persisted chats remain intact |
| Cancel search or generation | User cancel to last work/stream event, outstanding fetch termination, and time until the next request can run |
| Idle expiration | Configured keep-alive, actual idle eviction time, model residency before/after, and next-search reload penalty |
| Explicit model unload | Unload request to response, request to absence from `/api/ps`, runner process exit if applicable, and time until memory readings settle |
| Reload after unload | Load-only duration, then first real searched answer from submission to first text/completion; compare with a warm retained model |

Use only supported runtime controls. Context retirement or a new conversation is not proof that backend cache memory was freed. If the installed MLX backend exposes no supported context-only/cache eviction operation, record that limitation rather than silently substituting a whole-model unload.

Sample native process/system memory and provider residency throughout unload/reload, not only at endpoints. Define “settled” in advance, for example several consecutive one-second samples within a stated tolerance; impose a bounded observation window and report if it never settles. Log polling cadence and distinguish API model bytes, RSS, available physical footprint, compressor storage and swap traffic. System swap occupancy need not drop immediately when a model unloads.

Repeat representative lifecycle measurements at least three times where practical, after a short search session and after a longer conversation with searched turns. Report ranges and individual cold/rebuild events. Include cancellation during slow retrieval and during generation. Do not unload Echo per reply or shorten keep-alive as a default speed fix: measure the next-search cost and obtain an actual benefit first.

## Stage 6 — verify, deliver, and stop at real approval gates

Run focused regression tests for changed routing, retrieval, cancellation, context packets and provenance. Then re-run the same live-search suite with fresh queries and the captured-evidence suite. Use the same 4096 context, personality, output limits and comparable normal stack. Interleave comparisons where practical to reduce bias from network/engine changes; record service/runtime versions and configurations.

Deliver one readable report containing baseline versus changed median/p95 first useful answer, retrieval and completion times; slow transition traces; personality/grounding review; unload/reload timings and memory; representative actual answers; and failures/limitations. Include the original and changed configurations, backups and concrete rollback steps. A small blind output comparison for Dash is useful after automated and source-based review.

Aim toward approximately three seconds to first grounded web answer where the evidence and hardware allow it. Do not promise three-second completion for every query. Require materially improved live-search performance without lost source coverage, fabricated specifics, or personality regression. Report cases that remain slow and the stage responsible.

Continue authorized reversible diagnosis and fixes after the model switch. Do not stop after reporting synthetic inference speed or hand commands back to Dash. If a large download or paid runtime/training service becomes justified, finish the local evidence and quality gates first, then request approval for a specific candidate, size/cost, expected experiment and rollback. Do not make that the default next step while retrieval/personality construction remains unexamined.
