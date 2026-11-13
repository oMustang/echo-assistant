# Echo: audible search progress, deeper evidence, and measured context growth

Astra handoff, November 11, 2026. Planning only: no application, prompt, settings or model changes in this turn. Preserve the current improved length, immediate recall, single-generation direct path and strong under-20-word preference. That preference is not a hard cap. This plan supersedes the instruction to prohibit all search preambles in the previous recovery plan.

## Observed behavior and diagnosis

The frontend invokes auto-speech only after a complete response (`frontend/src/main.tsx:389` at inspection). The backend speech endpoint requires a completed assistant message. `providers/spoken_turn.py` streams provisional text, then discards it through `_replace` when a tool call follows. Therefore visible search-introduction words are neither separately queued for speech nor retained as the final answer. This is application behavior, not demonstrated TTS inability.

Recent direct turns started text in approximately 2.23–2.61 seconds, with native cache reuse around 1014–1016 tokens. Cache reuse has returned. These are backend text timings, not audible response time.

Two recent searched turns:

| Case | First generation/tool selection | Retrieval | Final prefill | Final decode | Completed text |
|---|---:|---:|---:|---:|---:|
| Store hours | 6.30 s | 2.48 s | 2.09 s | 2.58 s | 13.53 s |
| Weather | 5.49 s | 1.06 s | 1.87 s | 1.36 s | 9.85 s |

The field route_seconds now includes the first native generation, not just classification. Search-network time alone does not explain total delay. There is no reason to restore an unconditional separate intent model pass.

Search already attempts full pages, but only the first two results, each with 1.5 seconds; its caller allows 1.8 seconds total for enrichment. Extraction disables comments and tables. `passages()` picks two 900-character chunks by lexical counts. The native continuation then gets an evidence allowance of 300 estimated tokens, shared among sources. These are several independent losses of useful detail.

The latest weather source archived as a full page contained “Last Year's Weather” for 2025 and feedback-form text, while the request concerned tomorrow in 2026. Other sources were generic snippets. The refusal to assert a forecast was appropriate; the failed evidence selection is the actionable problem. A full-page flag does not establish relevance, date correctness or sufficient evidence.

## 1. Speak search progress while retrieval proceeds

Implement an explicit turn-scoped progress speech event and audio job, independent of a completed assistant message. Keep it separate from the final answer, but represent what was spoken in the UI so words do not mysteriously vanish. Preserve ordinary answer playback behavior initially.

Emit one brief acknowledgment when a valid search tool call is committed and retrieval starts. It must describe actual activity, not assert success. Allow a concise model-authored acknowledgment when it is a complete safe sentence; provide a simple application fallback when absent. Do not add a generation request to manufacture it. Update the current no-preamble instruction to permit one short search acknowledgment.

If earlier partial sentence playback is explored, require an explicit early tool-intent event before claiming search is running. Do not speculate about future tool use from arbitrary text. A committed-call acknowledgment is the reliable first version, although it cannot hide time already spent deciding to call the tool.

Run acknowledgment TTS concurrently with network retrieval. Queue the final answer after it without overlaps or duplicate speech. Both jobs must obey the same turn ID, auto-speak setting, mute, cancellation and interruption controls. Do not re-speak the acknowledgment in the final answer. Bound progress text and do not expose an arbitrary unauthenticated speech endpoint as a shortcut. Test cancellation before synthesis, during playback, during retrieval and when the final answer arrives early. Check whether concurrent local TTS competes with GPU inference before enabling broader sentence streaming.

Measure committed search → first acknowledgment audio, end of user utterance → first useful audio, and end of user utterance → final answer audio. A progress phrase improves intelligibility of a delay; it is not a measured latency reduction.

## 2. Make page evidence the normal retrieval path

Use snippets to discover and rank candidate URLs, not as the normal final evidence for detailed answers. Fetch relevant page bodies before claiming details. If all page access fails, say so briefly rather than silently presenting snippet-based claims as researched page content. A clearly labeled snippet fallback can remain for facts explicitly visible there; it must not satisfy the page-grounded acceptance gate.

Use a bounded concurrent reader for the best 2–3 relevant sources, with a measured approximately 3–4 second page deadline initially and an overall turn budget. Stop once adequate relevant evidence arrives instead of waiting for every slow source. Reuse HTTP connections where compatible with validated-IP/TLS handling; retain redirect, DNS, private-address, payload-size and timeout protections. Tune concurrency and deadlines from actual failure/timing records. Increasing all timeouts without selection changes is not the solution.

Prefer primary sources for product specifications, operating hours and forecasts. Read the relevant structured fields/tables and page sections, not only article prose. Support tables where needed; parse JSON-LD or domain-specific structured data only when its meaning/date is understood. Preserve units, labels, dates and qualifiers with the values. Reject historical weather, generic landing pages, consent text, feedback forms and empty navigation as answers to a specific current question. Title overlap alone is insufficient.

For Reddit requests, distinguish posts from useful comments; the current extractor explicitly excludes comments. Investigate available public or authorized access and permitted APIs. Record blocked/dynamic pages honestly; do not assume a .json URL always works or bypass access controls. Follow one relevant linked primary source when useful, rather than unbounded crawling. Explain when requested Reddit evidence could not be read.

Select coherent answer-bearing passages from downloaded text using question entities, requested attributes and date constraints, with nearby headings and qualifications. Keep full extracted text in a bounded source cache, separate from the model conversation. Do not feed entire unfiltered pages into the prompt.

Replace the universal 300-token evidence allowance with a measured adaptive budget: initially compare roughly 600–1200 tokens for a normal researched answer when the exact tokenizer budget permits, smaller for a single fact. Update settings validation coherently. Reserve space for the current request, recent dialogue, tool declarations, continuation protocol and output. If 4096 becomes tight, evaluate 8192; do not drop the current request or force a premature giant context increase. Short spoken output does not require shallow evidence.

Track retrieved, extracted, selected and actually rendered evidence separately. Record failure reasons, page/snippet provenance, selected passages and source dates. Set status to insufficient evidence when extraction succeeds but does not answer the question; transport success alone must not imply evidential success.

## 3. Reduce actual search latency

Instrument both model requests: native prefill/decode/cache counters, first useful content, tool-argument completion, discovery, individual page reads, extraction, evidence selection, final generation and audio. Current final-request metrics obscure where the first generation spends its 5–6 seconds.

Keep tool instructions and schema concise, and query arguments short without deleting needed location/date constraints. Permit a short acknowledgment, not a paragraph before calling the tool. Maintain one native direct/tool request and one searched-answer continuation. No new always-on classifier or shortening model.

Preserve rendered prefixes across search continuation and subsequent turns where budget permits. Audit prompt changes from retiring tool messages and the strict sliding history window. Test the existing 1024 MiB cache profile against 512 with actual saved-state success and memory pressure; a bigger cache is not an automatic speedup. Cache page bodies with sensible freshness and provenance, reuse them on immediate follow-ups, and refresh time-sensitive facts appropriately. Never re-search merely to recall which item was just recommended.

Measure baseline and candidate over warm/cold queries, first search, follow-ups, inaccessible pages and context retirement. Report median and p95 final-answer time and audible times separately. Deeper retrieval may take longer on some queries; demonstrate whether better passage selection and caching compensate. Do not claim hearing an acknowledgment makes the answer itself faster.

## 4. Grow usable context before attempting 128k or 256k

Increasing server allocation alone will not improve current conversational recall. `app.py` currently passes only the last eight messages in recent mode. Both context builders also cap estimated input at about 7000 tokens, and profiles/native validation currently stop at 65536. These independent application limits must be addressed deliberately.

Replace the fixed message cutoff with a bounded token-aware recent-conversation policy, preserving complete tool exchanges, corrections and unanswered requests. Retire old exchanges in blocks to avoid rebuilding the prefix on every turn. Keep archive storage separate from what enters the prompt. Maintain the user's preference against automatically reviving incidental old chatter.

Evaluate 8k, then 16k, then 32k with realistically occupied histories. Test recall of relevant details, later corrections, topic boundaries, irrelevant distractions and latency at multiple positions. Do not test only an empty large allocation. Larger capacity lets more supplied history be considered; it does not guarantee attention, accuracy or permanent memory and does not restore omitted history by itself.

Only consider 64k/128k/256k after verifying this exact model's supported context, template/runtime support, scaling requirements and Mac memory budget from model metadata and authoritative documentation. No unsupported claim that the current GGUF handles 256k well. Allocated capacity and occupied input have different costs; higher capacity can increase cache memory and longer actual input increases work. Obsidian remains a later explicit store for important durable facts, not a reason to keep every utterance in the active window.

## 5. Weight experiments after application fixes

Keep the current recovered IQ3_S model as the baseline. First seek a verified Q4_K_M or comparable publisher-documented Q4 quant of the same underlying checkpoint, if available. Confirm repository, source checkpoint, exact file, revision, hash, license and native template. Do not invent a filename or treat two differently fine-tuned checkpoints as a quantization-only comparison. Do not make a Q4 file by requantizing the existing lossy IQ3 model.

Q4_K_M is a reasonable comparison candidate, not a guaranteed quality or speed win. Unsloth's export documentation recommends that format; llama.cpp documents quantization tradeoffs. Compare grounded facts, tool selection, natural short speech, correction-following and realistic long-context recall, as well as prefill/decode speed, resident memory and swap. A higher precision weight file may consume more memory; measure on this Mac rather than copying a 16 GB discrete GPU report.

Changing uncensored/abliterated variants is a separate behavioral experiment. That label does not establish better memory, evidence use or personality. GGUF weight quantization, KV-cache quantization and model fine-tuning are separate variables. Keep KV Q8, reasoning off, no vision/MTP and context fixed for the weight comparison. Consider Q4 KV later only if large-context memory requires it, with its own quality tests. Do not change all of these together.

Useful Reddit follow-up: exact source checkpoint/GGUF revision and llama.cpp commit, GPU, actual occupied context, first-token/prefill/decode measurements, Q3-versus-Q4 quality comparison, and what “ASCII condensed” means. Their allocation claim does not establish constant total process memory or constant inference time.

References: [Unsloth GGUF export](https://unsloth.ai/docs/basics/inference-and-deployment/saving-to-gguf), [llama.cpp quantization documentation](https://github.com/ggml-org/llama.cpp/blob/master/tools/quantize/README.md). Use the installed pinned source for implementation details; current upstream documents are not proof that every newer option exists in the installed build.

## Delivery order and acceptance

Implement progress speech plus complete timing records first; then page-grounded retrieval and passage selection; then prefix/cache improvements; then modest context growth; finally controlled weight comparisons. Keep backups and isolate evaluations. Do not disturb the currently accepted conversational style while fixing retrieval.

Acceptance requires audible, once-only search progress; useful page evidence with correct dates/attributes; no false claim of page access; retained immediate recall; unchanged short-speech preference without enforced word truncation; no repeated tool loop or always-on preflight; and before/after end-to-end timing/memory results. Include blocked/dynamic pages and malformed source material in tests. Human-review unseen conversations and source entailment alongside automated checks.

If loopback remains blocked in the agent environment, report the exact error and leave live gates pending. Do not mark mocked provider tests as live model validation. Only this plan is authored now; implementation belongs to Sol after user authorization.
