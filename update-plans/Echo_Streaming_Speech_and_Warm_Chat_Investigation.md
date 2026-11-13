# Investigation: custom search speech and warm chat latency

November 11, 2026. Investigation and proposals only; no app/prompt/settings changes, runtime actions or model requests. Preserve the accepted search behavior and response length.

## Findings

The latest 12 recorded turns include nine native direct replies. Their first-text times range 3.24–4.17 s (median 3.69 s); complete-text times range 3.83–6.81 s (median 6.20 s). Native prefill alone ranges 3.20–4.13 s (median 3.64 s). Decode ranges 0.36–3.07 s. These are backend text measurements; persisted first-audio latency is unavailable.

Each of those direct replies uses one generation, not the retired intent preflight. Native logs show approximately 1024 cached tokens, then 347–474 freshly evaluated tokens at roughly 108–115 tokens/s. The delay before text is therefore mostly measured prefill. A three-word reply still took 3.47 s to begin. This does not establish hidden reasoning; reasoning-token telemetry is absent. Existing source configures reasoning off. The process record was absent at inspection, so do not claim a newly verified running-process command from it.

The application slices history to eight messages. Compact context reconstructs previous user messages from raw text but wraps the current request in a dated application packet. The next turn changes that representation, and sliding the window changes the history prefix. Logs show common prefixes near 1024–1025 tokens. These mechanisms are strong candidates for history-prefix churn; exact rendered-token A/B measurement must distinguish them from hybrid-state checkpoint behavior.

The log also records an approximately 1419.7 MiB saved state exceeding the 512 MiB prompt cache limit after a search. The earlier 1024 MiB candidate would not accommodate that specific state either. Larger cache alone cannot turn different token prefixes into identical ones.

Speech has three separate completion barriers:
- The frontend calls final-answer speech after chat completion.
- The speech endpoint ordinarily accepts only completed assistant messages.
- AudioWorker collects every audio result, concatenates it and writes one WAV before exposing readiness. It serializes jobs with a lock and one process.

Search introduction text is streamed visually, then `_replace` discards it once a valid tool call arrives. `_progress` carries no authored text. Both the app event and progress speech endpoint hard-code “Let me check that.” Thus the custom phrase never reaches TTS; the behavior is deliberate wiring, not the voice model refusing to speak it.

## Proposal A: speak the actual search introduction

First replace the fixed phrase with turn-owned, server-recorded model content suitable for speech. Reuse clean visible content from the existing generation; no extra rewrite or acknowledgment model call. Only fall back to a generic phrase when the model provides no usable acknowledgment. Keep a short introduction distinct from the grounded final answer and retain it in the visible conversation instead of silently deleting words already spoken.

At a validated tool call, enqueue that introduction immediately and start retrieval concurrently. This is a low-risk first change, but it still waits for tool arguments to finish. To speak earlier, expose early native tool-intent events and/or define stable spoken segments during streaming. Do not falsely claim a search is executing before it has committed. Do not infer tool execution solely from a phrase containing “search.”

Progress speech must be authorized by a server-owned turn and segment ID, not arbitrary client text. Deduplicate by segment sequence and ensure the final answer never repeats the introduction.

## Proposal B: incremental phrase/sentence speech for every answer

Build one ordered turn-scoped speech queue for introductions and final answers. Segment clean visible text at complete sentence boundaries initially, then compare natural clause boundaries for long sentences. Allow a small lookahead; do not make one TTS request per token/word or split names, dates, numbers, negations and qualifications. Flush the final remainder when generation completes.

Start synthesis of the first stable segment while later text is generated. Play it as soon as its audio is ready. Synthesize the next segment while the first plays, with bounded queue depth and backpressure. Preserve consistent voice and pace; compare audible joins and prosody before lowering segment size. No second resident TTS model or parallel GPU inference pool by default.

The current audio worker returns only at full job completion. Short segment jobs can enable incremental playback without immediately rewriting the worker transport. Exposing audio chunks from one synthesis call is a later experiment, contingent on this installed model/API providing useful incremental chunks. Do not assume the generator automatically produces low-latency audio for arbitrary partial text.

Use the same chat turn ID throughout. Do not reuse `say()` unchanged: it resets audio, increments the epoch and replaces the active turn ID. Support exactly-once playback, mute, stop, barge-in, new-chat navigation, playback failures and cancellation at every queued/running stage. Cancellation must drop queued stale work; the current worker waits for an in-flight native job, so measure its effect on the next turn rather than assuming immediate compute cancellation.

Do not speak tool JSON, reasoning, protocol markers or provisional content that may later be revoked. The current ContentFilter can revoke text on an orphan reasoning close; spoken audio cannot be revoked. Define which filtered segments are irrevocably committed and test those cases before streaming audio. Search preambles must remain separate from unverified factual answers.

If a reply is one short sentence, sentence-level speech may save little text-generation time. Streaming does not remove the 3–4 seconds before the first token. It should be paired with Proposal C.

## Proposal C: reduce repeated input processing

Use a stable serialized conversation representation for retained turns. Keep current and historical user-message formatting consistent; keep system/tool definitions fixed. Preserve compact native tool exchanges while their turns remain in the active context. Bound sources and store full extracted pages outside the conversation.

Replace per-turn sliding retirement with token-budgeted block retirement: append normally while there is room, retire complete old exchanges only at a defined budget boundary, then accept one measured rebuild. Preserve immediate recall, corrections and unanswered requests. Avoid an arbitrary four-message deletion that splits tool groups. This does not require allocating 128k or 256k.

Compare exact rendered token prefixes and actual cached/evaluated tokens on controlled sequences: several ordinary turns, a search, a follow-up, and a retirement boundary. Record checkpoint restore behavior separately. A matching text prefix is potential reuse, not proof of restored recurrent state.

Consolidate duplicate system/style instructions only after the representation experiment, and test separately. Shortening a static cached system prompt by itself will not necessarily reduce the repeatedly evaluated history suffix. Keep the accepted voice and search policy; do not strip tool semantics merely to improve a benchmark.

Only then compare 512 MiB versus an adequately sized bounded cache (for example 2048 MiB given the observed 1419.7 MiB state), subject to actual save/restore success, memory pressure and swap. Preserve the existing weights, context, KV precision and sampling during causal comparisons. No new classifier or separate warm-up generation per turn.

## Measurements and delivery order

1. Correct the custom-introduction handoff and add timestamps for generated first text, first stable spoken segment, tool commitment, TTS queue/start/ready, first playback and final playback. Persist them with turn/segment IDs.
2. A/B stable conversation prefixes and block retirement; this targets normal-chat first-token delay directly.
3. Add incremental sentence speech, then evaluate clause splitting and GPU contention.
4. Benchmark cache capacity and optional audio transport changes only if the measured bottleneck remains.

Report cold and warm runs separately. Use at least 20 varied warm direct turns plus searches, interruptions, short one-sentence replies and long requested explanations. Target a material reduction from the observed 3.69 s median first text, and measure microphone-to-first-audio independently. Do not present early status audio as faster final-answer generation. Preserve useful source grounding, recall and conversational tone. These are proposals, not measured speedup claims.
