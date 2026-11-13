# Runtime, search and custom voice evaluation — November 12, 2026

Artifacts: `benchmark-results/runtime-search-20261113` (UTC date). Before-change source/testing backup: `local-backups/20261113-004512-899764`. No push, production model selection change or operating-system update. Temporary servers were stopped after testing.

## Runtime results

M1 Max, 32 GiB, macOS 15.4. Warm-up excluded, six varied short requests, temperature zero, 96-token maximum. Weights were loaded separately; no simultaneous LLM residency. Downloads finished before the matched search runs and confirmed baseline.

| Candidate | Output tokens/sec, median | First text, median | Complete text, median |
|---|---:|---:|---:|
| Current recovered IQ3_S / pinned llama.cpp | 14.91 | 0.488 s | 2.168 s |
| Current configuration, confirmation run | 14.88 | 0.493 s | 2.183 s |
| MLX Community Qwen3.8-27B 4-bit / mlx-lm 0.32.2 | 20.96 | 0.742 s | 2.462 s |

MLX improved decoding approximately 41%; this did **not** establish an end-to-end latency improvement. It used in-process generation and fresh request KV caches; llama.cpp used HTTP with normal prefix reuse. Quantization, templates and response lengths also differ. These are whole-candidate measurements, not an isolated kernel comparison. MLX reported peak Metal allocation about 15.52 decimal GB. Full Echo tool handling, grounded-answer quality, cancellation, long-prompt prefill and speech coexistence have not been accepted for MLX. Original application runtime remains selected.

MLX model: `mlx-community/Qwen3.8-27B-4bit`, revision `b935172e4bb5dcd0543774a34748fb92422e3027`. Packages live in `.tools/mlx-comparison-venv`, separate from Echo's environment. Metadata, raw responses and environment freeze are in the artifact directory.

### Splash is staged, not tested

Source: <https://github.com/paperniuk/splash/tree/apple7-m1-kernels>, commit `5967821462f2be152bab3feb4174e11dd6f1ada1`, cloned to `.tools/splash-m1`.

Model: `incoai/Qwen3.8-27B-Splash`, reviewed revision `9d27070b71f7142c6b6025f03ac011d70a73cb48`, 4-bit target with DFlash draft. Saved `splash-candidate.json` and its package manifest. The large Splash model package has not been downloaded. The compatible MLX comparison above is a separate candidate.

The fork's Makefile requires macOS **26.4+**, Metal 4.0 and a recent full Xcode/Metal compiler. This Mac is on 15.4; `make platform-check` also reports missing `metal`. The user will update after this work. No OS upgrade or wired-memory changes were attempted.

After updating:

1. Install/select a compatible recent Xcode with Metal tools; verify `sw_vers`, `xcodebuild -version` and `xcrun -sdk macosx -f metal`.
2. Stop Test Echo and verify ports/model ownership. Make a new source/testing backup.
3. Run `make -C .tools/splash-m1 platform-check`, then build with `make -C .tools/splash-m1 -j4`. Review any source revision changes before rebuilding.
4. Start `.tools/splash-m1/splash serve --model incoai/Qwen3.8-27B-Splash --max-context 4K --max-memory 22G --default-reasoning-effort none`. The package installer downloads/verifies artifacts. Record actual package revision and admission/memory status; preserve headroom for speech and macOS. Do not bypass failed memory admission by changing kernel wired limits.
5. Run `.venv/bin/python scripts/benchmark_runtime_candidate.py --url http://127.0.0.1:8000 --model incoai/Qwen3.8-27B-Splash --label splash-m1 --output benchmark-results/runtime-search-20261113/splash.json`. Exclude first request. Inspect output/usage and `/status`; the script distinguishes server-native telemetry from observed streaming throughput.
6. Before selecting it for Echo, compare identical real application prompts/evidence, tool calls, thinking-off behavior, cancellation, contextual follow-ups, first factual text/audio and speech-model coexistence. Measure both native and candidate again after the OS change: this session's pre-update baseline alone cannot isolate runtime gains.

Build/runtime requirements: <https://raw.githubusercontent.com/paperniuk/splash/apple7-m1-kernels/DEVELOPMENT.md>.

## Matched search evaluation

Six identical public queries per provider, fresh isolated conversations and cleared application caches, same current 27B/personality/settings, no query-specific answers or stored search-result speedups. First greeting excluded. Tavily: existing keyless basic, three full-page results, hosted answer off. Parallel: free accountless MCP `https://search.parallel.ai/mcp`, returned page excerpts, first three sources, same downstream selector. No paid API key was found/configured; direct fast/turbo modes have not been benchmarked.

| Metric | Tavily keyless | Parallel keyless MCP |
|---|---:|---:|
| Median retrieval, all six attempts | 1.958 s | 0.864 s |
| Median completed text, five completed turns each | 8.242 s | 7.233 s |
| Model protocol failures | 1/6 | 1/6 |

Completed-text latency includes wrong answers/refusals; it is **not** correct-answer latency. Fast failed turns are excluded from this completed-text median. Raw all-attempt medians remain separately labelled in JSON.

Manual review:

| Task | Parallel | Tavily |
|---|---|---|
| Gateway Arch official height | Supported 630 feet | Supported 630 feet |
| Louvre Tuesday opening | Correctly closed | Correctly closed |
| Sacramento Tower Bridge opening year | Correct 1935 | Tool-protocol failure; no protocol spoken |
| Wedgwood bakery/address | Refused address although retrieved official page had it | Wrong address paired with correct business name |
| Downtown Tacoma used bookstore | Supported city/address; requested downtown location not established | No verified address |
| Bloedel adult admission | Tool-protocol failure | Gave summer $26 instead of current standard $22 |

Three clear full-task passes for Parallel; two for Tavily. Tacoma is partial, not counted as a full pass. Small diagnostic set, not a broad accuracy claim. Parallel is suitable for further optional trials; this does not pass an accuracy gate for a default-provider promotion.

Primary checks: <https://www.louvre.fr/en/visit/hours-admission>, <https://www.grandcentralbakery.com/wedgwood>, <https://bloedelreserve.org/visit/hours-admission/>. Source/evidence copies and raw model events remain in the isolated run databases/JSON.

### Concrete failure mechanism

Parallel returned the correct Wedgwood street address and both Bloedel seasonal prices. Our current lexical/coherent-unit passage selector discarded useful fact blocks while retaining promotional/footer text. The model subsequently answered from incomplete evidence or emitted rejected tool syntax. In other turns the model failed location or seasonal qualification despite retrieval. This is not solely an upstream search-provider issue.

Tried a general selector experiment (paragraph boundaries, plural normalization and title context); review still found poor ranking. Rejected it and restored `backend/im/retrieval_evidence.py` byte-for-byte from the pre-task backup. The rejected experiment is preserved outside application code. No new answer/business/domain special cases were introduced.

Next retrieval work: build a fixed-packet, independently varied holdout evaluation for fact retention and entailment, including unlabeled addresses, qualified prices, ordered tables and locality. Compare a proper relevance reranker/structural packing strategy against current selection before further live-provider tuning. Include added CPU time and full Echo answer time; preserve category/date labels. Provider-returned excerpts may be cached/stale and are not a promise of current full-page reading.

### Browser speech measurements

Actual Chromium, local app, current 27B, Parallel MCP and new designed American Qwen voice. Cold first greeting excluded. Two fresh searches reached first factual answer playback at **6.700/6.857 s**, correctly answering Sydney Harbour Bridge opening year and Space Needle height. Generic cue playback: 0.708 s first synthesis, 0.073 s cached use.

Startup warm-up now synthesizes/caches the generic `Let me check.` instead of an unused `Ready.`. A third fresh search (Golden Gate Bridge main span) spoke that cue at **0.064 s**, factual answer at **7.013 s**. This cache contains only the expressly requested generic cue, not search answers. Browser scheduling measurements do not include physical speaker/acoustic delay.

Normal robot-head reply first audio: **2.092 s**, excited delivery. Normal chat immediately after two searches: **5.805 s**, with about **4.200 s prefill for 460 evaluated tokens**. Search grounded continuations spent roughly 4–5 seconds on prefill. Context processing/prefix reuse remains a major bottleneck.

## Custom voices

Downloaded/prepared pinned `mlx-community/Qwen3-TTS-12Hz-1.7B-VoiceDesign-8bit`, revision `f90d617701d9f7f4ca499291e0b57f2b3c2fd2ee`. All generation remains local/offline at runtime. Three text-designed soft adult female profiles: neutral American, southern British, and fluent English with a gentle German accent. No reference recordings or cloning setup.

Nine WAV auditions (warm, amused, tiny laugh per accent) and an HTML listening page: `benchmark-results/runtime-search-20261113/voice-auditions/index.html`. Warm first PCM chunks 0.167–0.193 seconds, median 0.192. Cold first chunk 3.347 seconds. All nine samples matched supplied words after punctuation/case normalization in a local streaming-ASR audit; this is not a subjective accent/emotion score or proof against all run-on audio.

Preset Qwen choices removed from the testing interface. Custom profiles are selectable; Preview applies the selected speech model/voice/speed without saving an edited personality or unrelated pending settings. Testing defaults to designed American while the user auditions; production remains Kokoro af_heart. Legacy preset reading remains only for older saved configurations/rollback; old downloaded weights have not been destructively removed.

Delivery instructions now encourage appropriate warmth, amusement, excitement, seriousness or quiet more often. Sigh/laugh/pause remain brief occasional reactions. Same LLM pass, no extra classifier, no hard 20-word cap. All cues stripped before speech. Browser verified custom selector, British preview HTTP200, persisted chosen profile and no page errors.

VoiceDesign specifies identity in text, not a trained immutable speaker. Listen across the different sentences before choosing; exact identity/accent consistency is not guaranteed. After choosing a voice, assess whether a reusable synthetic speaker representation or dedicated voice fine-tune is needed without losing emotion controls. Official workflow/background: <https://github.com/QwenLM/Qwen3-TTS#voice-design-then-clone>.

## How to test now

Double-click `Test Echo Parallel.command` for current original LLM + free Parallel MCP + custom Qwen voice. The ordinary shortcut still defaults to SearXNG unless explicitly launched with another provider. Tavily was an optional evaluation, never the ordinary shortcut's default. The launcher now prints the effective provider.

Alternative: `scripts/test-echo --search-provider tavily`. Direct API requires locally configured `PARALLEL_API_KEY` and `--search-provider parallel-api`; `IM_PARALLEL_MODE=fast|turbo`. No keyless-to-paid fallback. No credentials should be pasted into chat. Free MCP is accountless with variable limits, not a guarantee of anonymity: queries/IP reach Parallel.

Health now identifies the configured API provider and last lookup state without requiring Docker or spending a background query. API-provider launches skip Docker/SearXNG startup; the existing container remains untouched. Source: <https://parallel.ai/mcp>, <https://docs.parallel.ai/search/modes>, <https://docs.parallel.ai/getting-started/pricing>.
