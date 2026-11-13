# Echo: expressive identity and latency findings

Investigation date: November 12, 2026 (local time). Documentation-only follow-up to the user's testing. No implementation, server startup, model installation, commit, or push is part of this follow-up. Existing working-tree changes predate this document.

## Findings

### 1. Voice identity and emotion are currently separate capabilities

The VoiceDesign path supplies the accent/speaker description again on each synthesis (`backend/im/voice.py`, `backend/im/audio_worker.py:78`). It does not anchor generation to a saved speaker recording. The user's report of different speakers across messages is consistent with this design. Reusing the description or random seed is not a demonstrated identity fix.

The saved-voice path uses immutable WAV references with the Base model, but deliberately removes `instruct` because the installed reference-synthesis path does not use it (`audio_worker.py:86`). That explains why freezing a voice did not satisfy the requirement: the user wants the expressive description-driven delivery as well as a consistent identity. The existing saved references should not be presented as a completed solution.

The delivery system already supports warm/amused/excited/serious/quiet and brief sigh/laugh instructions. These are requests to the synthesizer, not guaranteed acoustic events. Recent inspected audio records were neutral; that alone does not prove emotion selection is broken. Both cue selection and audible realization need separate evaluation.

Official Qwen documentation describes single-speaker Base fine-tuning, recommends one common reference recording across training samples, and demonstrates inference through `generate_custom_voice`. Its example uses CUDA. It does **not** establish that the resulting speaker supports the desired emotional instruction fidelity, nor that training and conversion work in this Mac's installed MLX stack. Source: [Qwen single-speaker fine-tuning instructions](https://github.com/QwenLM/Qwen3-TTS/blob/main/finetuning/README.md).

### 2. The observed 21.7-second search was mostly model prompt processing

One recent completed search had these recorded timings:

| Stage | Seconds |
| --- | ---: |
| Routing | 3.137 |
| Retrieval | 0.912 |
| Answer prompt processing | 15.625 |
| Answer generation | 1.959 |
| Total | 21.725 |

The final answer processed 2,012 input tokens with **zero cached tokens reused**. Stage timings can overlap or use different boundaries; they are not an exact additive accounting of total time. This example contradicts the generated conversational claim that retrieval itself was the bottleneck.

The recent accuracy fix replaces the application system instructions for the final answer (`backend/im/providers/spoken_turn.py:170–175`) and removes tool declarations. That makes the final phase answer-only and prevents the earlier tool-syntax failure, but changes the beginning of the rendered prompt. This is a strong explanation for cache loss, not yet a controlled causal measurement. Returning to an ordinary chat may also invalidate the previous answer prefix. Tool declarations can affect the template prefix independently of the prose instructions.

Keep the accuracy fix's properties: real retrieved evidence, matching completed tool call/result, preserved personality/history, no available tools in final synthesis, and protocol-output guards. Simply restoring the old routing prompt would risk restoring the failure.

### 3. Ordinary spoken chat has an additional buffering delay

The direct-answer path accumulates the answer before emitting its speech segment (`spoken_turn.py:105`). The grounded search-answer path already emits completed sentences (`spoken_turn.py:206`). Thus normal chat can display text while speech waits for the entire response.

Recent completed ordinary replies inspected ranged from about 1.58 to 4.62 seconds of model-turn time. Examples reused 1,774 of 1,840 input tokens and 1,705 of 1,778 tokens, with prompt processing of 1.05 and 0.90 seconds respectively. Another reply spent 3.70 seconds processing its prompt. These observations show cache behavior varies; they do not constitute a matched before/after regression benchmark. Incomplete/interrupted records with missing final timings should be excluded from completed-turn comparisons.

Recent warm VoiceDesign syntheses produced their first audio chunk in approximately 0.224–0.244 seconds. A cold generation after a model switch took 1.397 seconds. The worker clears the previous TTS model on a switch (`audio_worker.py:19`), so cold loading is a plausible additional delay when auditioning modes. Complete synthesis time is different from time to first audio. Neither backend metric establishes when audio actually became audible in the browser.

## Proposed implementation plan — not executed

### Priority 1: recover search prompt reuse without losing accuracy

1. Capture matched rendered prompts and runtime timing records for ordinary chat, explicit search, semantic search, and the first ordinary chat after search. Measure the shared token prefix, not just source-string similarity. Record actual cache/slot behavior and context truncation.
2. Separate stable application/personality instructions from short phase-specific instructions placed near the turn's end. Keep the final request tool-free and retain the honest evidence exchange. Inspect the native template's tool-schema placement; a stable prose prefix alone may be insufficient.
3. Replay a small fixed evidence set to isolate model latency from provider variance, then validate live retrieval separately. Include the earlier tool-syntax/query-echo failures and contextual/private-reference routing cases.
4. Compare matched warm and cold runs: prompt tokens reused, prompt-processing time, first answer token, first grounded sentence/audio, total time, and answer correctness. Do not change runtime residency, slots, or memory allocation without evidence that it helps within the current memory budget.

Acceptance: no tool/protocol leakage, no loss of supported factual qualifiers or personality, and repeatable reduction in answer-prefill latency. Report median and tail timings alongside sample count; do not promise a fixed total latency from one observed search.

### Priority 2: reduce ordinary speech wait

1. Instrument request-to-first-text, first speakable sentence, synthesis start/first chunk, and browser playback start. Separate cold voice loads from warm turns and separate response length from processing speed.
2. Reuse sentence streaming for direct answers only once they are safe to speak. A tool-capable routing response may contain a provisional preamble or a late tool call; do not speak it prematurely. Determine whether the current provider can establish the final-answer branch early enough, or needs a different routing boundary.
3. Preserve delivery-cue filtering, protocol guards, cancellation, and audio ordering. Validate short replies, multi-sentence replies, interrupted replies, late tool calls, and search-off mode.
4. Avoid repeated TTS model switches during steady-state measurements. Do not keep multiple large voice models resident merely to hide audition loading costs.

Acceptance: earlier actual playback for multi-sentence direct replies, no provisional search content spoken, no duplicated/missing sentences, and no memory or cancellation regression. A single-sentence reply may see little benefit.

### Priority 3: test stable expressive speaker feasibility

1. Establish a listening set with the same speaker across neutral, warm, amused, serious, excited and quiet delivery, plus a short sigh and chuckle. Include different message lengths and consecutive replies. Compare identity consistency, naturalness, emotional controllability, first-audio latency and memory use separately.
2. Inspect whether a trained CustomVoice speaker can retain instruction-based emotional control in the actual inference implementation, and whether its checkpoint can be converted and run by the pinned MLX stack. First use a small proof of capability; do not launch a large training job or download based on the API name alone.
3. If feasible, prepare consistent-speaker training material with varied delivery. Independently generated VoiceDesign lines must be screened for speaker drift before becoming training data. The existing short audition WAVs are anchors, not an established expressive training corpus. Determine compute requirements before choosing local or external training.
4. If that route fails, evaluate prosody-preserving voice conversion as a separate experiment. It adds another model/stage and may harm latency or expression, so it is a fallback requiring measurement, not a default recommendation.
5. Test native sigh/chuckle realization first. If unreliable, evaluate a few identity-matched, bounded event clips with appropriate placement and cancellation. Downloading/fixing those brief sounds can work independently of solving open-ended expressive speech. Do not rely on literal “ha ha” text or repeated laugh syllables.

Acceptance: the user recognizes one speaker across the listening set and prefers the emotional delivery to the existing Base reference mode. Retain the current selectable modes until the replacement passes identity, expression and latency checks. A stable seed or a copied WAV alone does not meet this requirement.

## Boundaries and next-session handoff

- Start with prompt/cache diagnosis and direct-speech timing; both have concrete local evidence and avoid speculative model replacement.
- Preserve conversations, saved personality, selected settings, and existing working-tree changes. Before future implementation, take a fresh source/database backup; use isolated replay fixtures for benchmarks.
- No additional Metal, Strata, or Flash-Next work is proposed. The user's restriction remains: pursue those only with evidence of improved tokens/sec. This investigation does not provide that evidence.
- The timings above come from recent local records inspected during this follow-up; no fresh benchmark or runtime startup was performed for this document. Existing earlier test results belong to the prior implementation and are not validation of these proposed changes.
- Related implementation record: [Fixed voices and search follow-up](FIXED_VOICES_AND_SEARCH_20261112.md). This document supersedes any implication that the saved Base voices fully satisfy the user's expressive-identity requirement.
