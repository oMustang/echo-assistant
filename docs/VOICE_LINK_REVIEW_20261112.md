# Supplied speech links: findings and revised implementation — November 12, 2026

Read all six supplied pages, the publicly rendered comment sections, and several expanded reply branches. Deleted/removed replies and every collapsed reply are not recoverable from those pages; direct Reddit JSON returned403. This is research, not a local model-quality benchmark. No speech model installed, microphone activated, personality changed or production configuration promoted. Public leaderboard A100/CPU snapshots are saved in benchmark-results/voice-research-20261112/. Dates displayed by Reddit's cached pages differ; relative 'hours ago' labels are not used as evidence of release date.

## What each link contributes

1. [Best local ASR/TTS](https://www.reddit.com/r/LocalLLaMA/comments/1xmnepj/best_asr_tts_models_to_date_to_use_locally/): comments disagree sharply about Parakeet quality and Breeze naturalness. They suggest Phonon, Pocket, Qwen ASR, Nemotron and VoxCPM2. Language, microphone, implementation and conversion matter. Keep current Qwen ASR as the control; compare candidate recognizers on identical real utterances instead of treating Reddit rankings or batched GPU throughput as conversational latency.

2. [Leaderboard discussion](https://www.reddit.com/r/LocalLLaMA/comments/1xj2wjk/the_open_tts_leaderboard_from_hugging_face/): the important distinction is model/voice quality versus runtime efficiency. Comments challenge using automated naturalness/intelligibility scores as an emotional-expressiveness ranking. Some reported missing models may be filter-related. Do not infer that a high Kokoro score establishes acting quality.

3. [HF Open TTS leaderboard](https://huggingface.co/spaces/hf-audio/open_tts_leaderboard): inspected the actual Space's public streaming table, both A100 and CPU, plus its [evaluation code/methodology](https://github.com/huggingface/open-tts-leaderboard). Main throughput uses H200/batching; streaming uses batch1, excludes warmup, and reports first-chunk p50/p95. Snapshot A100 Qwen1.7B CustomVoice audio.cpp median22ms versus faster-qwen3-tts389ms; configurations differ, so this is a lead for runtime comparison, not a controlled speedup. CPU Phonon31M median19.5ms and Pocket125.9ms are HF hardware results, not M1 Max results. First chunk may include silence and excludes Echo's LLM delay. WER/SIM/UTMOS do not directly establish emotional control. No claim of a single overall winner.

4. [Natural voice discussion](https://www.reddit.com/r/LocalLLaMA/comments/1xcpjbk/what_is_currently_best_open_source_tts_model_for/): recurring candidates include Drama3, Breeze2, VoxCPM2, Ming3, Qwen3 and smaller CPU models. Reports mix audiobooks, cloning and conversation. Drama3's size and some reported generation delays make it a poor first parallel workload next to27B Qwen. VoxCPM2 deserves a controlled secondary comparison: official project documents streaming and style-guided cloning in a2B model. [Official VoxCPM2](https://github.com/OpenBMB/VoxCPM).

5. [Faster Chatterbox CUDA](https://www.reddit.com/r/LocalLLaMA/comments/1mza0wy/made_chatterbox_tts_a_bit_faster_again_on_cuda/): CUDA graph capture and reducing synchronization overhead provide a useful lesson about runtimes, but those kernels do not transfer directly to Apple Metal. Comments note persistent warm processes, hardware-dependent gains and speed/quality tradeoffs. Whisper-based regeneration/best-of-N is unsuitable as the normal latency path. Keep modern Turbo/Nano comparison; do not transplant a year-old CUDA fork into the Mac environment.

6. [OmniVoice cloning discussion](https://www.reddit.com/r/LocalLLaMA/comments/1xs46nh/omni_voice_is_the_fastest_and_best_voice_clone/): promising cloning/accent reports, with counterreports about consistency, voice-sample sensitivity, limited delivery control and repeated generations. [Official OmniVoice](https://github.com/k2-fsa/OmniVoice) has nonverbal symbols and phoneme correction; it does not have no tags. Its documented voice-design attributes are narrower than general emotional acting. [audio.cpp's implementation](https://github.com/0xShug0/audio.cpp/blob/main/docs/models/omnivoice.md) explicitly describes chunked pseudo-streaming, not model-native waveform streaming. Use as a comparison if first-take quality justifies it. Maintainer confirms current pretrained checkpoint is noncommercial in [issue258](https://github.com/k2-fsa/OmniVoice/issues/258); code license does not establish weight license. This is relevant to an eventual distributed app, not a blocker for the present personal comparison.

## Changes to the shortlist

- Keep Qwen3-TTS1.7B CustomVoice as a compact expressive control. Compare MLX with audio.cpp on the same Mac, voice, text and model precision, allowing for conversion differences. [audio.cpp](https://github.com/0xShug0/audio.cpp) supports Metal and streamed Qwen; its README also flags outdated Apple XCFramework packaging, so runtime CLI success and framework packaging are distinct. No promised CUDA-to-Mac speedup.
- Add BreezeTTS2 as a high-priority expressive comparison, conditional on memory headroom. It supports reference-voice direction with natural-language instructions. [Official project](https://github.com/breezeblue-ai/breeze-tts). The [Gust MLX server](https://github.com/Shoofio/gust-breeze-tts-2-mlx-server) reports206ms first audio with direction and8.9GB memory on M4 Pro48GB. Not an M1 measurement; combined residency may exceed comfortable32GB usage. Official weights/self-hosted outputs have research/noncommercial terms. Keep its default8081 port away from Echo's existing llama-server8081.
- Add Phonon31M as a CPU speed/low-contention comparison alongside Pocket. [Model card](https://huggingface.co/gradium/phonon-31m-en) documents streaming and Apache2 weights/voices. It is not established as an expressive/tag-controlled equivalent. Custom voice design/cloning uses Gradium Studio; local inference after downloading voice embeddings is distinct from fully local voice creation. Do not upload a user voice automatically. Phonon40M variants have different licenses.
- VoxCPM2 is the next broader style-and-cloning candidate if the first pair fails. OmniVoice and Ming remain secondary; Chatterbox is retained for explicit event comparison. Avoid downloading every candidate before eliminating unsuitable memory/streaming paths.
- ASR choice remains empirical: current Qwen0.6B versus Nemotron live sessions and Parakeet EOU/Ultra, as described in VOICE_RESEARCH_20261112.md. The supplied reports do not justify replacing the current recognizer without microphone-based tests.

## Revised emotion and prompting design

Qwen27B (dialogue model) and Qwen3-TTS (voice synthesizer) are different roles. The dialogue model should decide wording and intended delivery in the same inference pass. The synthesis adapter applies that intent while preserving a stable speaker identity. No second LLM call solely to classify emotion.

Represent three things separately internally:

- Stable speaker: selected preset, reference prompt or explicitly trained Echo voice. Reuse its embedding; do not recreate voice identity each sentence.
- Delivery: a short direction such as 'dryly amused, relaxed pace'. Neutral is valid. Do not mandate theatrical events or generic cheerful assistant delivery every turn.
- Vocal event: an optional laugh, sigh or similar sound at a specific phrase boundary. Store it with its position; an end-of-sentence chuckle is different from laughing through a sentence.

Backend mappings must reflect actual model capabilities:

| Backend | Delivery | Explicit event |
|---|---|---|
| Qwen1.7B CustomVoice | separate instruct argument with packaged speaker id | do not assume arbitrary bracketed tags are trained controls |
| Qwen Base cloning | reference speech carries style; separate general instruct is not exposed by the standard clone API | unsupported events must not be spoken as words |
| Breeze2 | voice-direction instruction with reference voice | verified English spelling such as `(chuckles)` or `(sighs)` |
| Chatterbox Turbo/Nano | map only controls supported by selected variant | its documented syntax, e.g. `[chuckle]` |
| OmniVoice | documented speaker attributes; do not promise general emotion instruction | e.g. `[laughter]`, `[sigh]` |
| Phonon | voice embedding; additional style behavior unverified | no documented generic event contract established here |

[Qwen's official wrapper](https://github.com/QwenLM/Qwen3-TTS/blob/main/qwen_tts/inference/qwen3_tts_model.py) separates CustomVoice, VoiceDesign and Base;0.6B CustomVoice ignores instruction. Do not choose0.6B expecting1.7B's controls. Designing a voice once then cloning it does not automatically preserve arbitrary per-turn instruction steering.

Breeze's [tag documentation](https://docs.breezeblue.ai/guides/audio-tags) was readable via its public Markdown endpoint. It now describes the multilingual product; exact tag coverage must also be checked against the downloaded open checkpoint. Do not assume every cloud product tag exists in every older local checkpoint.

A conceptual turn could contain delivery='dryly amused', text='You really committed to that idea.', event='chuckle' after the sentence. The app maps that into the actual synthesizer call. This is an internal representation, not a requirement to make the dialogue model output a full JSON document before speaking.

Test compact leading delivery metadata versus neutral/no-metadata using the same full personality prompt. Stream normal text once the small metadata prefix is resolved; never wait for a complete response envelope. Measure the prefix's generation overhead and malformed/missing-prefix behavior. Use bounded parsing and explicit typed speech events so partial cues, tool calls or instructions cannot reach playback. Drop unsupported control metadata while retaining the valid spoken words. Literal quoted brackets must remain distinguishable from control syntax. Do not add voice instructions to web-search queries or source passages.

Add a short prompt clause for spoken replies: keep the established character, normally one brief sentence, strongly prefer under20 words, choose delivery appropriate to the immediate exchange, and avoid habitual closing questions or stock enthusiasm. This does not replace factual grounding rules. Keep style examples varied and independent of search test cases.

## Acceptance tests added to the approved pipeline work

1. First-take, short conversational responses across neutral, playful, frustrated, comforting and quiet delivery. Listen blind where feasible; no cherry-picked retries.
2. Identical words under differing delivery instructions; check both audible distinction and stable voice identity. Test chosen cloned voice with direction, not just preset demos.
3. Event placement, unsupported tag handling, quoted bracketed text, streaming-split markers, source text containing control-like text, raw tool syntax and cancellation midway through a cue.
4. Record ASR endpoint-to-send, first meaningful answer audio, p50/p95, total speech completion, interruptions, playback underruns, Qwen slowdown and memory pressure with27B resident. Separate warmup, acknowledgment, first PCM chunk and first audible words.
5. Preserve rollback and manual text/review mode. Keep full-duplex capture, immediate local playback stop, turn invalidation and independent ASR/TTS execution from the previous implementation order.

Research complete; runtime/model comparisons and speech-pipeline implementation are still pending. No switch justified by reading alone.

## User correction — supersedes cloning-based shortlist priorities

User: 'I dont care about voice cloning at all, just lightweight speed and emotion at the core'. Voice cloning, reference preparation, speaker likeness scores, custom voice design and accent imitation are removed from implementation requirements. Use a fixed built-in voice; do not download or benchmark cloning paths.

Revised comparison order:
1. Chatterbox Nano110M as the lightweight expressive candidate. Explicit vocal events are documented; broad, reliably steerable emotional delivery is not established by its tag support alone. CoreML port currently completes a whole segment before yielding audio. Measure short-turn first meaningful audio and emotion quality before selecting it.
2. Qwen3-TTS1.7B CustomVoice as the preset-voice emotion-control comparison, using separate style instructions and streamed audio. Larger than Nano; quantify extra residency and contention with27B Qwen. The0.6B version is not a drop-in for instruction-driven emotion.
3. Ming3.0-TTS0.5B only if the first pair fails the emotion requirement; documented control is relevant, but4.4GB/M4 near-real-time report could be a speed/memory regression on this Mac.
Pocket/Phonon may remain tiny streaming baselines, not accepted emotion-capable choices without evidence. Breeze's reported8.9GB Mac footprint and OmniVoice's cloning strengths no longer justify prioritizing them. No arbitrary event spam: pleasant prosody, restrained emotion and character-consistent delivery matter more than adding a laugh/sigh to every turn.

No cloning-specific interface, reference-audio workflow, likeness benchmark or second LLM call should be built. Maintain the existing short-response preference and same-inference delivery metadata experiment. Select by first-take emotional delivery, first audible words, memory and interruption behavior with the current dialogue model resident. This is revised research scope, not a completed model benchmark.
