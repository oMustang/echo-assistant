# Echo: restore speaking speed and a short, natural voice

Handoff to Sol — November 11, 2026. **Planning only in this turn. No implementation, runtime restart, model call, prompt installation or settings change was performed.**

This plan supersedes the always-on semantic preflight and the “no word quota” personality guidance from the previous pass. Keep the native model, Metal placement, recent conversational recall and public-search capability. Dash wants a physical speaking companion: few words, room for future emotional expression, no assistant reports. Implement after Dash resumes with Sol; do not silently promote a failed experiment.

## 1. Diagnosis supported by this actual exchange

Read-only inspection of `~/Library/Application Support/InnerMonologue/testing/im.sqlite3`, `llamacpp.log`, the process record and current source found:

| Turn | Intent pass | Answer prefill | First text | Complete text | Answer decode |
|---|---:|---:|---:|---:|---:|
| Wake up | 4.12 s | 5.69 s | 9.84 s | 10.74 s | 0.90 s |
| Hair preference | 4.88 s | 6.28 s | 11.19 s | 13.84 s | 2.65 s |
| Doesn't matter | 4.96 s | 6.58 s | 11.57 s | 12.42 s | 0.85 s |
| Comforter search | 6.21 s | 8.17 s | 16.49 s | 20.70 s | 4.21 s |
| Thanks | 5.64 s | 7.48 s | 13.15 s | 13.97 s | 0.82 s |
| Which one? | 5.85 s | 7.51 s | 13.40 s | 13.85 s | 0.45 s |

All six answer requests report **cached_tokens = 0**. Retrieval on the comforter turn took **2.07 s**; most of its delay was inference, not the web. These are backend text timings, not microphone-to-speaker latency. Do not claim the old experience literally took zero seconds without a matched measurement.

`providers/intent.py` runs a separate 192-token-cap structured decision before every auto-mode reply, even greetings and thanks. `search_policy.py` then makes a second generation request with a different system prompt. Both use the one native slot. The server repeatedly reports:

- Only about 3 initial tokens in common when switching prompts.
- “forcing full prompt re-processing due to lack of cache data” for hybrid/recurrent memory.
- Prompt state sizes around **767–779 MiB**, exceeding `--cache-ram 512`; saving is skipped and the prompt cache has zero entries. These sizes include state beyond the smaller headline saved-prompt size. Do not budget from the latter alone.

The regression is two full prefill workloads per conversational turn, compounded by unusable prompt-state caching. A shorter final answer alone cannot fix a 13-second first-token delay.

Thinking is **configured off**: the recorded launch includes `--reasoning off --no-reasoning-preserve`; request/template code passes `enable_thinking: false`. Current timings attribute the delay to prefill. `reasoning_tokens: null` is missing telemetry, not proof of zero reasoning. Confirm actual rendered template and streamed reasoning fields during validation; do not mistake old startup warnings in the append-only log for current settings.

The active personality is saved version 7. It explicitly says “there is no word quota,” while multiple application prompt layers repeat style instructions. That guidance is too permissive for this product. The answer sampler currently logs temperature 1.0, while the intent pass uses 0.0; hold sampling fixed during architecture comparisons.

Recent recall worked: the three-word reminder correctly retained the recommendation. Preserve that behavior. The product recommendation itself still needs grounding review: retrieved comparison material does not automatically establish the best warmth rating for this person's bedroom. Recall success does not validate the original claim.

## 2. First implementation priority: one inference request for ordinary conversation

Target `providers/search_policy.py`, `providers/llamacpp.py`, `providers/intent.py`, `context.py`, and related tests/benchmarks.

Replace unconditional intent-then-answer with **one native request that can either speak directly or request the single allowed web_search tool**. Use the existing normalized tool-call events and existing query validation as starting points. Ordinary answers and clarification questions must stream from that first request; they must not wait for a classifier followed by another answer model call. Search turns may make one tool-selection request, one retrieval operation, then one grounded answer request. No recursive search loop, speculative duplicate requests or hidden rewrite call.

Before integrating, run a small isolated compatibility probe against this exact GGUF, native template and pinned llama.cpp commit. Confirm auto tool selection, non-thinking rendering, fragmented tool-call assembly and a valid assistant/tool continuation. Server support alone does not prove this model reliably selects tools. Inspect the local pinned server documentation and source; do not assume another runtime's tool protocol applies.

Implementation requirements:

1. Keep a stable, compact system instruction and tool declaration across requests. Tool definitions must be included in native template rendering and token budgeting, not just the generation payload. The current `render_tokens()` API only supplies messages; extend it coherently.
2. Stream direct spoken content promptly. Never show or speak tool arguments, reasoning or JSON. Handle mixed content/tool events explicitly: a preamble is not the final answer, and no partial tool arguments may execute. Do not synthesize speech until the response type is settled.
3. Validate exactly the supported tool and one bounded public query. Preserve the current privacy boundary: do not feed saved private memories into query construction unnecessarily. Test query leakage, source restrictions and quoted instructions.
4. Preserve semantic topic resolution using ordered recent dialogue. No return to a “contains search” rule, domain-specific replacements, or a growing list of phrase exceptions. Interpret explicit lookup requests, indirect local requests, new topics, unanswered requests and follow-ups by meaning.
5. Search off must prohibit tool execution. Search always should request a lookup when a usable subject is available; genuine ambiguity must still allow clarification. Confirm the exact native controls and test these modes rather than blindly forcing an invalid query.
6. Append tool result data using the template's actual tool protocol, including matching call identifiers. Ground the continuation in the returned evidence. Keep tools/template stable where supported; enforce the one-search limit application-side even if the model requests another tool.
7. Cancellation, malformed/truncated calls and search failures must produce honest states, never fabricated success. An invalid call must not trigger a fallback query assembled from an old topic.
8. If native auto-tool selection fails the live gate, stop promotion and document the failure. A possible next experiment is a single structured response containing either spoken text or a query, with incremental parsing; it must still answer direct turns in one generation. Do not silently reinstall the two-call preflight or add a second resident model.

Do not ship a routing change solely because mocked integration tests pass. They did not catch the last latency regression or prove model quality.

## 3. Cache and context: preserve useful dialogue without repeated full prefill

Keep recent user/assistant exchanges, including unanswered requests after interruption. Keep full chat archives on disk, but do not auto-retrieve incidental old chatter. Do not add Obsidian or emotional-state features in this work.

Audit the actual rendered token sequence across direct turns, search continuations, the turn after search, and rolling context retirement. The compact builder currently replaces historical application packets with original text; this saves space but can change the prefix after a search. A strict sliding four-exchange window also changes the prefix as it advances. Neither logical similarity nor `cache_prompt=true` proves native reuse.

Use one stable conversational representation for generation and continuation, retaining small tool-result packets while those recent turns are active. Keep original transcript and full source excerpts separately for display/audit. Bound total evidence and retire complete old exchanges/tool groups at controlled boundaries; preserve the latest request and recent named recommendation. Do not break `fit_context()` by assuming every turn is exactly a user/assistant pair once tool messages are introduced. Measure the deliberate rebuild at retirement separately from warm turns.

Treat cache capacity as a measured secondary fix, not a substitute for eliminating the unconditional preflight. Compare the existing 512 MiB profile against 1024 and, only if required by total concurrent saved states, 2048 MiB in isolated tests. Record prompt-state save success, resident memory, memory pressure and swap. The log already shows why 512 cannot save these states, but does not establish which larger setting is best. Do not add slots, raise context beyond 4096, or change weights/KV quantization to hide this regression.

Keep thinking off. Leave model, batch settings and sampling constant until this architecture is measured; tune one variable at a time afterward.

## 4. Replace the voice contract: few words, spoken naturally

Consolidate style into one authoritative short voice instruction instead of repeating long, partially conflicting paragraphs in `RULES`, `SPOKEN_STYLE`, `ANSWER_RULES` and the saved personality. Retain essential grounding and tool-safety instructions, expressed once. Remove “no word quota.” Preserve the old saved prompt as a version before installing the replacement in testing.

Use this as the candidate voice contract, not a guaranteed final personality:

> You are Echo, a physical robot speaking to someone nearby. Be direct, relaxed and a little opinionated. Say the useful thing, then stop.
>
> Default to one short sentence, usually 3–12 words and no more than 20. Brief acknowledgments can be one or two words. Spend words on the answer, not politeness, reassurance, explanations of your role or invitations to keep talking. Do not add a question unless a missing detail prevents a useful answer.
>
> No bullet points, numbered lists, headings or spoken citations. If explicitly asked for more detail, explain in short connected speech, normally under 40 words. Longer output is for an explicitly requested written artifact or information that would be misleading if shortened. Do not omit a necessary uncertainty or safety qualification to meet a count.
>
> When invited to imagine a preference, choose something concrete without hedging or inventing bodily experiences. Follow the current subject and corrections. Use recent conversation for references. Verify specifics when needed; never turn an assumption, search ranking or earlier answer into a fact.

Naturalness means committing to a useful answer without assistant ceremony, not mechanically lowercasing everything or inserting slang. Do not train on exact transcript replies as acceptance targets. Evaluate broad categories and unseen paraphrases.

Set a conservative spoken output-token ceiling as a backup; trial 64–96 tokens against the live suite. Tokens are not words. Separate concise speech from explicit detailed/written-artifact budgets so the limit cannot silently cut off legitimate work. Treat finish_reason=length as an incomplete reply, not success. Do not cut output at an arbitrary word, call a second model to shorten it, or hide a truncated statement behind punctuation. If a sentence-boundary limiter is later needed, prove it cannot remove negations, qualifications or requested information before enabling it.

Count visible words and spoken words separately. Future emotional delivery needs headroom, but no emotion tags, fabricated stage directions or emotion model should be added now.

## 5. Grounding and speech timing

Keep usable facts from snippets, but distinguish a source's product description from support for a personal recommendation. A ranking article is not evidence of consensus or suitability for a user's sleeping temperature. Prefer a concise qualified recommendation or one necessary question over confident invented fit. Test this with synthetic evidence across unrelated products; do not hard-code IKEA or Seattle behavior.

The frontend currently starts auto-speech after a completed answer (`frontend/src/main.tsx`, completed-message handler). Therefore total generation time also delays the speaker. First fix the demonstrated inference regression and shorten answers. Instrument TTS queue/start/first playable audio and playback onset before deciding whether sentence-level speech streaming is necessary. Streaming speech is a separate change requiring cancellation and stale-audio tests; do not bundle it into the routing fix without evidence.

## 6. Validation and release gates

Back up before implementation; preserve the existing uncommitted work. Use isolated test conversations. Capture current prompt hash, code revision/diff, model/runtime/profile identity and sampling. Keep production selection unchanged until the result is reviewed.

For every request record: number and purpose of inference calls; rendered input tokens; actual cached/evaluated tokens; prefill/decode time; tool decision/query; discovery/enrichment time; first useful text; completion; word count; finish reason; reasoning events; and available speech timings. Existing route_seconds combines several activities and the app currently stores only the final request's native counters: extend records to include every inference request. Preserve failures and cold/retirement cases separately from warm results.

Run a varied suite: greetings, acknowledgments, robot preferences, ordinary advice, arithmetic, explanation of the search feature, quoted/negated search instructions, indirect local recommendations, pronoun follow-ups, topic switches, failed/interrupted replies, missing information, poor snippets, explicit detail requests, and written artifacts. Include at least three unrelated multi-turn recommendation → acknowledgment → recall chains. Do not reward merely repeating an unsupported recommendation as factual correctness.

Compare three conditions with the same fixtures: current two-pass baseline, unified one-pass direct path, then the consolidated short prompt. Measure real web search separately from deterministic fixture retrieval. Repeat at least 20 warm conversational turns across several topics; include the first cold request, post-search follow-up and context-retirement request as separate categories. Use normal interactive sampling for quality review as well as a fixed-seed diagnostic run. A unit-test count is not a release gate for conversational quality.

Required before promotion:

- Exactly one generation for ordinary/clarifying turns; at most two for a searched answer. No hidden intent pass or rewrite.
- Warm direct replies recover materially toward the previous measured behavior. Provisional targets: median first useful text <= 2 s and p95 <= 3 s on this Mac, reported separately from cold starts and measured honestly. If missed, show the stage responsible and keep working; do not relabel a 12-second regression acceptable.
- Native counters demonstrate reuse on unchanged recent prefixes. No repeated forced full rebuilds on routine warm replies. Report actual rebuild costs at planned retirement boundaries.
- On default conversational cases, at least 95% of replies stay <= 20 words; median <= 12. No bullets, boilerplate offers or unnecessary closing questions in the release sample. Review helpfulness and truthfulness alongside counts; an empty or misleading answer fails.
- Preserve recent recommendation recall, correction handling and topic switching. No keyword-only routing, stale-topic query, leaked private context, tool protocol in speech or invented search status in the evaluation sample.
- No unexpected reasoning stream, no silent truncation, no regression in cancellation/ownership, no unacceptable memory pressure from caching.

Run focused unit/integration tests plus the real model path. If the agent's sandbox again blocks loopback, report the exact boundary and mark live acceptance pending; do not claim a live pass or ask repeatedly for unavailable escalation. Prepare a single reproducible evaluation command, not a pile of manual troubleshooting steps.

Deliver actual before/after timings and representative unseen replies, failed cases, files changed, rollback instructions and any remaining tradeoff. Restart only the owned test session when implementation is ready. Do not call the task successful because the prompt sounds better on paper.
