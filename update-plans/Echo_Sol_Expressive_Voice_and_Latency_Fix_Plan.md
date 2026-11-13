# Sol implementation plan: faster replies and one expressive voice

## Goal and user decisions

Fix search/chat latency first, then deliver one consistent designed speaker with varied emotion. Sighs and laughs should be slightly noticeable, occasional, and appropriate to the conversation. Personality and emotional expression matter, but must not sacrifice speed or speech quality.

The user wants one favorite designed voice, not three accents. The exact favorite recording/accent is still unspecified: use the currently selected description for exploratory auditions and let the user choose the actual recording before freezing the final identity. Start locally; discuss cost and obtain approval before paid compute. No push. This document is a plan, not evidence that the fixes have been implemented.

## What is established

- One recent search took 21.7 seconds: retrieval 0.9 seconds, answer prompt processing 15.6 seconds, answer generation 2.0 seconds. The answer reused zero cached tokens. Cache loss is the leading explanation; prove it with matched runs.
- `native_answer` replaces the beginning of the system prompt after search. It also removes tool declarations. Both can change the rendered prompt and invalidate cache reuse.
- Direct replies wait for complete generation before emitting speech. Grounded search replies already emit sentences.
- Warm VoiceDesign first-audio chunks took roughly 0.24 seconds in recent records. A cold voice switch took 1.4 seconds. Backend first chunk is not browser playback time.
- Installed MLX VoiceDesign routes directly to `generate_voice_design`, without speaker/reference conditioning. Base reference generation does not forward emotion instructions. Passing `ref_audio` to VoiceDesign or `instruct` to Base will not solve this.
- The existing saved Base voices did not satisfy the user's listening test. Do not relabel them as the solution.

Supporting investigation: [findings and measurements](../docs/VOICE_IDENTITY_AND_LATENCY_PLAN_20261112.md).

## 1. Establish a small reproducible baseline

Before edits, back up the dirty source tree and both databases. Preserve existing work, conversations, settings and personality. Use an isolated testing conversation and the currently pinned runtime. Do not spend time on Metal, Strata or Flash-Next without new evidence that they improve tokens/sec.

Use the existing benchmark infrastructure. Run the same sequence before and after each change: short ordinary chat, longer ordinary chat, explicit search, semantic search, then ordinary chat again. Repeat at least five times warm; report the cold run separately. Add a near-full-context case. Use saved evidence for model-only comparison, then a few live searches to verify the whole path. Never compare CPU timings to the existing GPU timings.

Record prompt tokens, cached tokens, prefill seconds, generation tokens/sec, request count, first text, first answer sentence, TTS first chunk, and actual browser playback start. Keep the spoken search announcement separate from first substantive answer audio. Existing frontend `playback-start` marks can be extended instead of inventing another timing system.

If GPU execution is unavailable in the agent environment, complete code/tests and provide the exact local benchmark command; label GPU performance unverified rather than drawing conclusions from CPU runs.

## 2. Fix search cache loss first

Files: `backend/im/providers/spoken_turn.py`, `backend/im/context.py`, `backend/im/providers/llamacpp.py`.

1. Split application instructions into a **stable common system block** and small **phase-specific instructions**. Keep personality, preferences, ordinary answer rules and voice rules byte-for-byte identical between routing and answering. Stop replacing the large system block after retrieval.
2. Make the common rules conditional: use available search tools when required; when a completed lookup is supplied, answer from its evidence. Put the final answer-only reminder at the end of the request in an application-controlled location supported by the actual template. Do not put trusted instructions inside untrusted page excerpts. Verify role support before choosing a late system/developer message.
3. Keep final synthesis tool-free: no tool declarations, no further execution, matching completed tool-call/result records, and existing protocol guards. Keep the explicit-query shortcut so a complete lookup needs only one answer generation. Do not restore the old conflicting routing instructions.
4. Use `LlamaCpp.render_tokens` (`/apply-template` plus `/tokenize`) to compare actual token prefixes for routing, final answer and subsequent chat. Inspect where the pinned template inserts tool declarations. A stable Python string is insufficient if the template still changes the first tokens.
5. First try the common system block with the stock template. If tool-schema placement still prevents useful reuse, evaluate a minimal explicit template override that places the stable system block before optional declarations, while retaining the model's native role/tool syntax. Keep this behind an opt-in flag and retain the old template for rollback. Validate `/apply-template` and actual generation use identical template settings. Do not adopt a custom template merely because its prefix is longer: it must also pass tool-routing and answer-quality checks.
6. Keep historical messages stable. The current conditional attachment of old evidence can also change a previous assistant message between requests; render retained evidence consistently, with its age/provenance, and test context trimming. Do not invent summaries or remove useful history just to improve cache statistics.

Tests: explicit lookup makes one answer request; semantic lookup still routes correctly; final answer cannot invoke another tool; search-off does not search; failed/empty evidence is reported honestly; personality survives; business/location/price qualifiers remain supported; earlier tool-syntax and query-echo failures stay fixed. Add a rendered-prefix integration check using the pinned template, not only mocked message objects.

Acceptance: repeated searched answers show useful cache reuse and materially lower prefill than the 15.6-second example on matched warm runs, without accuracy regression. Target at least a 50% median prefill reduction on the replay set; this is a target, not a promised result. Report total latency too. If cache reuse remains low, document the exact first differing tokens and slot behavior before changing runtime flags. The current runtime has one parallel slot; do not add slots or increase context casually on this memory budget.

## 3. Start speech earlier where it is safe

Files: `backend/im/providers/spoken_turn.py`, `backend/im/voice.py`, audio scheduling in `backend/im/app.py` and `frontend/src/main.tsx`.

1. Extract the existing grounded-answer sentence emission into one shared implementation using `ContentFilter`, delivery-cue filtering and `reject_protocol`. Cover abbreviations, decimals, incomplete punctuation and final fragments so naive punctuation splitting does not produce awkward audio.
2. Use it immediately for ordinary replies when search is off, and for any genuinely tool-free answer phase. Preserve complete text and natural response length; do not make replies empty or truncate them for speed.
3. In automatic search mode, do **not** assume the first ordinary text token means no tool call will follow. The present provider only settles that at the terminal event. Keep speech buffered for this branch unless a protocol-enforced answer/tool decision can be established earlier. This is a deliberate remaining limit, not a completed streaming fix.
4. If that remaining wait is significant after the cache fix, benchmark a short constrained route decision followed by a tool-free answer against the current single-pass path. Reuse existing intent/provider support where possible. Adopt it only if actual playback improves after counting the extra request and prompt processing, and routing quality remains intact. Do not add a second model call to every chat on intuition alone.
5. Preserve audio order, interruption and queue bounds. Apply a sigh/chuckle only to the first segment of a reply; map later segments to the underlying delivery so sentence streaming does not repeat the reaction. Keep one TTS model resident. Measure LLM/TTS contention because overlapping them can slow generation on shared hardware.

Acceptance: earlier browser playback on multi-sentence tool-free replies, no leaked provisional search preambles, no repeated audio/cues, and clean cancellation. Short one-sentence replies may gain little; prefill reduction is the main expected win for those. Keep warm TTS first-chunk latency near its measured baseline.

## 4. Solve voice identity without flattening emotion

Do this as a bounded local audition before changing the app default. No open-ended model hunt or automatic downloads.

### A. Cheapest local experiment: richer reference conditioning

Generate a small set of candidate recordings for the chosen description, and have the user pick one identity. Preserve that recording and transcript with hashes. Test whether Base cloning of a more expressive reference improves delivery compared with the existing very short warm references. If useful, try a small reference bank of the **same perceptual speaker** in warm/amused/serious deliveries and select a reference from the existing delivery cue.

This is an experiment in acoustic conditioning, not instruction support. Independently generated VoiceDesign samples may be different speakers: reject any that drift rather than building that inconsistency into the bank. Do not assume a longer reference is better; compare short candidates and prefill cost. Stop this route if expression remains flat, identity changes between references, or latency increases materially. The previous Base result makes this a low-confidence, inexpensive test—not the expected finished product.

### B. Preferred route if A fails: one trained CustomVoice speaker

The 1.7B CustomVoice architecture supports a named speaker plus style instructions. Use existing preset speakers only as an internal control to verify emotion plumbing; they are not the user's requested final identity. [Official Qwen model capabilities](https://github.com/QwenLM/Qwen3-TTS#released-models-description-and-download).

Qwen supplies a single-speaker Base fine-tuning workflow and demonstrates its exported speaker through `generate_custom_voice`. However, that tutorial does not prove preservation of emotional instruction following. Its example uses CUDA; it is not a ready-made local Mac training recipe. [Official fine-tuning workflow](https://github.com/QwenLM/Qwen3-TTS/blob/main/finetuning/README.md).

Before training, inspect the training input/loss and export path: determine whether style instructions are actually learned or preserved, and whether the checkpoint can load in the installed MLX CustomVoice path with its speaker mapping. A checkpoint labeled CustomVoice is not enough. Do not retrain on unrelated VoiceDesign identities or assume a few seconds of reference audio form a useful training corpus.

Prepare a tiny proof of capability only after establishing a viable training/export path. Use consistent-speaker, varied-expression recordings and held-out sentences. Require an audition showing both identity and controllable emotion before scaling the dataset. If this cannot run locally, produce a concrete compute estimate and ask the user before paid work. Do not silently substitute an online inference service.

Voice conversion is a last resort: it adds another synthesis stage and may harm prosody and latency. Do not implement it unless these simpler paths fail and a small measured prototype meets the same speed/quality gate.

### C. Listening gate and reactions

Use 8–12 held-out conversational lines across neutral, warm, amused, serious, excited and quiet delivery, including one sigh and one chuckle. Include repeated text under different emotions and different text under the same emotion. Save the requested cue and actual audio so failures in cue selection can be distinguished from failures in synthesis. Compare against current VoiceDesign for expression and Base for identity; let the user judge the favorite speaker.

Ask for slightly noticeable, brief reactions when context fits; do not add them to every reply. If native reactions are unreliable, audition a few small identity-matched sigh/chuckle clips and insert them once through the cancellable audio queue. Never speak stage directions. Clips are an optional repair for reactions, not a substitute for emotional speech.

Acceptance: user recognizes one speaker and prefers its expression to the current saved Base mode. On matched warm runs, target no more than 100 ms extra median first-chunk latency and no more than 10% regression in end-to-end playback latency. These are provisional engineering budgets, not user-specified tolerances or measured results. Report memory, intelligibility, gaps between segments and truncation/runaway audio as well. A candidate that misses the gate stays experimental.

## 5. Validation and handoff

Run the relevant existing tests first: `tests/test_spoken_turn.py`, `tests/test_llamacpp.py`, `tests/test_response_time.py`, `tests/test_conversation_regressions.py`, and voice tests for any voice changes. Run the frontend voice tests/build if playback code changes. Then run the broader backend suite once before handing off. Passing mocked tests is not evidence of voice quality or GPU speed.

Deliver, in order:

1. A baseline/after timing table and the cache fix with a simple rollback.
2. Safe sentence streaming, explicitly identifying any auto-search branch still buffered.
3. A small voice audition with a recommendation supported by listening and timings; or a specific feasibility blocker and priced next step if local work cannot solve it.
4. Exact launch/test instructions, test results and remaining limits. Leave changes local for review; do not push.

Do not block the latency fixes on voice training. Do not call this complete merely because a voice stays consistent: expressive delivery is part of the requirement.
