# Fixed voices and search follow-up — November 12, 2026

## Runtime decision

The user updated to macOS 27.2.1 and installed Xcode 27.2 (27B52). Xcode is selected. Its `metal` executable is a placeholder and reports a missing Metal Toolchain. `xcodebuild -downloadComponent MetalToolchain` failed fetching the component catalog, with RequestedBuild 27B47. The existing llama.cpp runtime and a tiny MLX GPU calculation also failed to reach MTLCompilerService from this execution environment. These observations do not establish that the user's ordinary Terminal has the same service-access problem.

The user then narrowed the task: use Flash-Next only if it is expected to increase tokens/sec, and pursue Metal only if Strata would improve tokens/sec. **Metal, Splash and Flash-Next work stopped. No Strata or Flash-Next installation/download or runtime promotion was performed.**

Current Strata Mac documentation reports 7.9 tokens/sec for an SSD-streaming M1 Max case (34 GB), versus Echo's earlier 14.9 tokens/sec on its resident recovered 27B. These are different models and workloads, not a controlled head-to-head comparison. They do not support an expectation of a speed win on this 32 GB Mac. Source: https://github.com/Niko1221/Strata/blob/main/docs/MAC.md . The earlier user link was https://www.reddit.com/r/Qwen_AI/s/NzJ8sWQDLr .

## Saved synthetic voices

The old VoiceDesign path sends a description on every synthesis; it has no persistent speaker reference. Different generated lines can sound like different speakers. Added an optional Base-model path that always reuses the same immutable recording and exact transcript for each accent. This follows Qwen's designed-voice-then-clone workflow: https://github.com/QwenLM/Qwen3-TTS#voice-design-then-clone . It uses synthetic Echo audition recordings; no human reference voice is required.

- Model: `mlx-community/Qwen3-TTS-12Hz-1.7B-Base-8bit`, revision `e7dd0585652209fa0d7783659aad4e8a324de11c`.
- Downloaded and verified all model/tokenizer files against pinned Hugging Face Git/LFS hashes. Standard local Hugging Face cache; runtime is offline. About 3.1 GB of weights including the speech tokenizer.
- References: `assets/voices/{soft-american,soft-british,soft-german}.wav`, selected from the existing warm auditions (3.28, 4.08 and 4.40 seconds). `assets/voices/manifest.json` records hashes, transcript and origin.
- `scripts/prepare-fixed-voices` freezes available audition recordings and explicitly prepares model weights. `--references-only` performs no download. Re-running never replaces an established speaker, and corrupted recordings are rejected.
- The audio lane clears the previously loaded TTS model on a model switch to avoid retaining multiple large voice models.
- UI: **Qwen3-TTS · saved consistent voices**. The expressive-description mode remains available.

**Tradeoff:** the installed MLX Base reference path does not use direct emotion instructions. The interface says so. It does not silently pass ignored `instruct` or preset `voice` fields. Expression from text is possible, but equivalence to VoiceDesign emotion controls is not established. Saved reference identity is fixed; perfect perceptual identity across all generated speech is not promised.

No production or testing voice selection was changed. Loading the pinned offline model was confirmed; CPU synthesis was stopped after over two minutes without an audio chunk. This is not a successful synthesis or voice-quality acceptance test. GPU audition remains necessary. No generated fixed-voice audio is claimed as verified.

## Search

Direct probes from this session initially failed ordinary DNS. Local socket binding now works. Outbound HTTPS works with a diagnostic-only encrypted-DNS fallback in `.tools/dns-fallback`; it is not imported by ordinary Echo launchers and does not alter system DNS or app networking.

- Parallel keyless MCP returned readable evidence for Space Needle height and for a Seattle selvedge-denim-store lookup. The latter discovery completed in 2.33 seconds. Raw evidence/selected passages: `benchmark-results/post-update-20261112/parallel-denim.json`.
- Tavily returned HTTP 429. No retry, quota evasion, paid account or paid fallback was enabled.
- Existing failed application turns did not retain their error messages, so their exact causes cannot be retrospectively proven. Failed turns now persist their user-facing, redacted error and exception type in turn metrics.
- Reproduced the real full-model failure on CPU with the original personality and real Parallel evidence: retrieval succeeded, then model tool syntax caused the safety filter to stop the turn. Disabling tool calls while retaining routing instructions/declarations was insufficient; an intermediate revision only echoed the query.
- The final answer phase now removes tool declarations, replaces only application routing mechanics with answer-only rules, preserves the saved personality/preferences/history/date, and receives the completed lookup as a matching tool-call/result pair. Explicit application-owned searches are recorded honestly as such and still use just one model generation. Semantic routing and opt-in bounded recovery retain their existing tool budgets. The protocol speech guard remains.
- Complete polite requests such as "Can you do a search for ...?" now use the explicit-query path, avoiding a model tool-formatting step. Contextual/private-reference guards remain; Search off still disables lookup. Topic-specific answers or business names were not hardcoded.
- Network failures/timeouts now produce truthful provider-unavailable/timeout traces and warnings. Health treats those states as unavailable. The Components panel displays provider and failure details instead of only a bare state.

Use **Test Echo Parallel.command** for the verified reachable provider. Ordinary Test Echo still defaults to SearXNG. A CPU functional rerun completed the denim request with a named Blue Owl recommendation and no protocol error. Its Ballard description was present in a retrieved directory excerpt; that is source attribution, not independent geographic verification. Two separate factual lookups also completed without errors: Space Needle height (605 feet) and Sydney Harbour Bridge opening year (1932), each supported by selected evidence. These are a small functional check, not an accuracy benchmark. CPU timing is excluded from GPU performance claims. Provider reachability and these few functional checks do not establish correctness of every full model answer; the existing passage selector still has known relevance/qualification limits.

## Validation and preservation

The frontend tests (six) and TypeScript/Vite build passed after the health/voice UI changes. Backend checks cover the answer-phase protocol change as well as the voice path; final counts are recorded below. Fixed-voice tests check immutable references, integrity rejection, actual synthesis-option forwarding, and the absence of ignored instruction/voice arguments using an inference double. They do not measure perceived voice similarity.

Before-source/production backup: `local-backups/20261113-020952-334798`. Existing dirty/untracked project work was preserved. User conversations, personality, runtime manifests and selected settings were not edited. No commit/push or production promotion.

Final validation: **253 backend tests pass**, including the updated explicit-lookup trace assertions; six frontend tests and the build pass. User databases remain production64/testing368 messages, both SQLite integrity checks OK.

Final source/testing backup: `local-backups/20261113-025224-290318`; manifest hashes, SQLite integrity, and inclusion of all three reference WAVs verified. All owned processes stopped; ports 8765/8081/8000 free.
