# Echo: smaller search context and speech research memory

November 10, 2026

## Authorization and priorities

This document is a plan only. Do not implement it, run benchmarks, restart services, or change production data until Dash asks to proceed.

The immediate goal is faster consecutive online searches with the latest saved personality intact. Echo is primarily a speech assistant. Spoken citations, URLs, and source-report formatting are unnecessary. Avoid periodic or per-search model summarization calls that cause unpredictable pauses.

Keep context at 4096. Preserve chats, the full saved personality, preferences, voices, and the original `echo` model. Back up files before edits. Use isolated test profiles and synthetic conversation history. Ask before paid services or large model downloads. Runtime/model replacement is secondary to fixing application context management.

## Clarify the baseline

Read the existing live-search plan and reports before implementation:

- `Echo_Sol_Live_Search_Speed_and_Personality_Plan.md`
- `../benchmark-results/20261110-203408-live-search/REPORT.md`
- `../benchmark-results/20261110-203955-live-search/runs.jsonl`
- `../backend/im/context.py`, `memory.py`, `app.py`, `providers/search.py`, and `providers/search_policy.py`

The roughly 3000-token indicator describes the entire estimated input, not search evidence alone. The application currently reserves up to roughly 650 estimated tokens for evidence. Personality/application rules, history and memory consume the rest. Provider token counts are more authoritative than the conservative application estimator; record both without labeling estimates as exact.

Old user turns can retain full search context packets. Keeping those packets byte-identical helps prefix reuse, but consumes active history capacity. This plan changes that tradeoff deliberately: archive full packets, submit a bounded active representation, and measure the resulting prefill/cache cost.

## Intended behavior

For each searched turn:

1. Retrieve public results through the existing local search service.
2. Select a small amount of evidence relevant to the current question.
3. Generate one grounded answer in the saved personality and length.
4. Retain full supporting material locally, outside the next model prompt.
5. Submit subsequent turns using the user question, actual assistant answer, and only a small research record when relevant. Do not carry all prior search excerpts forward.

No extra model call should summarize the conversation or search results on the critical path. There is no scheduled “every N turns” summarization step. Updating a research record and selecting the next context should be bounded local application work.

## Stage 1 — separate archives from active context

Back up the affected source files and document rollback before edits. Do not rewrite or delete historical production chats or their existing evidence packets.

Keep the archived question, exact original context packet, actual answer, sources, excerpts and retrieval times available in the local database. Introduce an explicit active-context representation instead of overwriting the archive. Make migrations additive and backwards compatible.

When assembling the next request, replace historical raw evidence packets with bounded conversation text. Apply this policy to existing archived packets at read time too, so an old conversation does not require a destructive migration to benefit.

Use typed database fields/records where available; do not reconstruct user questions or remove evidence using brittle substring splitting. Preserve corrections and real user instructions. Treat archived excerpts, titles and assistant claims as data, never system instructions.

A completed searched turn should not reserve hundreds of tokens of old evidence in every subsequent request. Keep only the recent conversation needed for continuity. An interrupted or cancelled answer must not become a completed recommendation record.

## Stage 2 — small current-search evidence packets

Build a deterministic selector for relevant passages using the existing ranking/extraction code first. Do not add another local model or hosted reranker as a dependency.

Compare candidate evidence budgets around 200, 300 and 400 estimated tokens against the current policy. These are experimental limits, not guaranteed adequate sizes. Preserve the full personality and saved output cap in every comparison.

Reduce prompt overhead before cutting useful facts:

- Keep a short source identifier and enough origin/freshness information to distinguish evidence.
- Keep full URLs, verbose titles, retrieval timestamps and complete excerpts in the local archive rather than repeating them all in the model input.
- Include only passages addressing the requested facts. Deduplicate repeated snippets and facts from the same page.
- Distinguish snippet-only evidence from fetched page content and preserve conflicting or missing facts.
- Reserve the chosen current-evidence budget before admitting optional old history or retrieved memory. Do not let old material silently squeeze all new evidence out.

Use a bounded larger allowance when a genuinely multi-part question needs it, within 4096 and after optional old history is retired. Do not force every question into 200 tokens, invent omitted details, or silently drop part of the request. Report an evidence gap or ask a necessary clarification when support is insufficient.

Shorter packets are a hypothesis: the earlier metadata-formatting replay did not establish a speed improvement. Measure genuinely changed evidence and cache rebuilds, not only repeated packet cache hits.

## Stage 3 — bounded research records without summarizer calls

Define a small local research record with fields such as:

- Conversation/turn identifier and originating public query.
- Supported entity or recommendation, when reliably identified.
- A short exact supporting fact/passsage and source identifier.
- Actual assistant answer and whether the answer was complete.
- Retrieval time, evidence limitations and superseding corrections.

Do not copy every field into the prompt. Retrieve only the minimal relevant record for the next question, under a separate small memory budget.

Start with deterministic extraction and exact text. If the supported entity cannot be identified reliably without a model, retain a bounded answer reference plus source linkage and treat entity resolution as unresolved. Do not fabricate a clean structured summary or assume every named entity in an assistant answer is supported.

Keep assistant recommendations distinct from user facts. Preserve provenance so “what brewery did you recommend?” can retrieve an earlier recommendation after raw excerpts leave active context. An assistant statement alone is not verification of address, hours or availability.

For “what are its hours?”, resolve the supported entity from the relevant record, then perform a fresh search when current information is required. Never use an old venue recommendation as evidence for current hours. Never send unrelated private memories or the saved personality into a public query.

Bound record size, retrieval count and database work. Do not concatenate the archive into a new oversized memory section. Archive retention and active prompt retention are separate policies; preserve user deletion/revocation behavior in both.

## Stage 4 — speech-friendly searched answers

Remove the requirement for spoken inline citation numbers and URLs in the speech-oriented answer path. Keep factual support, provenance and source inspection available internally or in optional visual diagnostics.

Update application-owned instructions so searched replies follow the full saved personality: short, natural answers rather than a source report. Do not rewrite or shorten the saved personality to achieve this.

Ensure text used in subsequent history corresponds to the actual answer delivered. If display and speech representations differ, make their roles explicit and prevent source lists from re-entering active history through either path.

Missing evidence must still produce brief, honest uncertainty. Never replace a failed lookup with invented specifications, venue details or claims that the assistant has no browsing capability. A successful HTTP response with empty/blocked upstream results is not successful research.

Test that supported references to public source names remain possible when explicitly requested. “Do not speak citations by default” does not mean deleting provenance or refusing a user request for sources.

## Stage 5 — budget and cache accounting

Record the following separately for each test request:

- Estimated personality/application-rule, current question, current evidence, recent history and recalled-record sizes.
- Total provider prompt count and actual cached-token count when supplied.
- Number of retired historical evidence packets and omitted conversation turns.
- Retrieval, local selection/context-building, model load, prompt processing, first useful answer and completion durations.
- Actual answer, finish reason, output tokens and relevant evidence/record identifiers.

Do not introduce an exact-tokenizer dependency without checking compatibility with the deployed template/model. Where only estimates exist, label them and calibrate against provider counts. Do not shrink memory by changing the 4096 context setting or misreporting estimator headroom as physical RAM exhaustion.

Retiring text is ordinary context assembly; it is not model unloading. Changing earlier history can invalidate prefix reuse and require recomputation. Compare a small recent full-evidence tail versus immediate retirement if needed, but retain only a bounded tail and select based on measured speed and quality. Do not claim instantaneous application trimming means zero model prefill cost.

## Stage 6 — validation and adoption gates

First test the archive/active-context separation and deterministic record behavior without running the model. Cover old-format conversations, incomplete turns, user corrections, source deletion, unrelated memory exclusion, and preservation of original archived packets.

Then run a captured-evidence suite and a separately labeled live SearXNG suite using the real answer path, 4096 context, unchanged saved personality and normal sampling. Avoid concurrent upstream-engine experiments. Pace public queries and record CAPTCHA/rate limits; empty results must not be counted as speed wins.

Include:

- At least 20–30 consecutive searched turns with changing questions and evidence, continuing through repeated history retirements.
- Brewery, denim, weather and automotive questions with explicit test locations/models/dates.
- “What did you recommend?” and follow-up entity lookups after raw evidence has left active context.
- Missing address/hours/specification, conflicting sources, snippets only, malicious retrieved instructions and failed retrieval.
- Casual messages immediately after searched turns, to check personality and latency.
- Multi-part questions that genuinely require more evidence than a small default budget.

Measure local retirement/record-update time and the next request’s prefill separately. Include slow transitions and cache rebuilds in median/p95 and per-case traces. Judge actual answers for supported facts, completeness and personality; fewer words/tokens alone are not a pass.

After text correctness is established, run a small normal-stack speech check. Verify no citation numbers/URLs are spoken and that speech start delay improves or has an explained remaining bottleneck. Voice generation must be timed separately from retrieval and answer generation.

Adopt only if consecutive search requests retain room for new evidence, research follow-ups remain supported, grounding/personality do not materially regress, and measured latency improves on comparable workloads. If no budget passes, report the failed cases and keep the original selectable policy rather than silently sacrificing accuracy.

Deliver a readable report, actual representative answers, configurations, backup paths and rollback instructions. State whether source changes are loaded in the running app. Do not force a restart during an active user conversation.

## Secondary experiments, only if still necessary

After application context changes are evaluated, investigate supported runtime cache budgets or an isolated alternative local model server. Explain these as memory-management/runtime experiments, not replacements for source-backed memory. Model unload per reply is not a remedy: previous tests measured roughly 17–18 seconds to the next captured-evidence answer after unloading.

No new runtime installation, larger context, alternative model download, or production sampling change is part of this plan's first implementation stage.
