# Astra plan implementation checkpoint

## Implemented locally

- Tool-free direct replies now emit completed speech sentences during generation instead of waiting for the entire answer. Automatic tool-capable replies remain buffered until routing finishes; provisional speech is never committed on the assumption that no tool call will follow.
- Direct and grounded replies share the sentence filter. Decimal splits and common title/initial abbreviations are held back, final fragments are flushed, protocol guards remain, and reaction delivery is changed to ordinary emotion on subsequent segments so a laugh/sigh/pause does not repeat.
- `IM_STABLE_SEARCH_PROMPT=1` enables the cache candidate. Routing and final answers retain the same system instruction block, with conditional search rules. Final synthesis still removes tool declarations and retains actual call/result evidence. Historical evidence is attached consistently in this mode. The existing answer-phase implementation remains the default pending live quality/performance acceptance. Unset the variable to roll back this candidate.
- `scripts/benchmark_prompt_cache.py` compares the existing strategy and candidate against the live pinned runtime, records actual rendered token-prefix overlap, cache usage, per-request timings, first answer speech-segment time, and answer text. It uses isolated in-memory conversation history and synthetic readable evidence, with no chat database writes. It includes short/long chat, explicit and semantic lookup, and post-search chat, with one warm-up sequence plus five measured sequences per strategy by default.

## GPU checks in this session

Both a tiny MLX matrix multiplication and the pinned GPU llama.cpp startup were attempted. Neither succeeded. MLX reports `Unable to reach MTLCompilerService` with lookup error 141 (`Reentrancy avoided`). The llama.cpp log records the same error while compiling Metal libraries, followed by failure to initialize MTL0 and exit during model loading. No inference server was left running.

This establishes a blocker in this execution environment, not a conclusion about ordinary user Terminal access. No toolchain installation or system-service repair was attempted. No CPU run was substituted for GPU performance evidence.

## Run the GPU comparison from Terminal

From the project directory, with Echo's test server stopped:

```sh
PYTHONPATH=backend .venv/bin/python scripts/benchmark_prompt_cache.py --start --runs 5
```

The command owns and stops its child server. If a pinned server is already running, omit `--start`. Results go into a fresh `benchmark-results/*-prompt-cache/` directory. It uses a synthetic concise personality to isolate mechanics; acceptance still requires replay with the saved personality, near-full context, real retrieval and browser playback. Do not treat the aggregate median across different turn types as the sole performance result: compare matching questions and answer-prefill metrics in `runs.jsonl`, and review answers for tool leakage or query echo. Prefix measurement HTTP calls add some harness overhead; provider-reported inference timings are the cleaner comparison.

If the candidate still has poor prefix overlap, inspect the template's tool-schema placement before changing runtime flags. No custom template or cache-size/parallelism changes have been promoted.

To audition the candidate in the existing isolated test launcher after the benchmark passes:

```sh
IM_STABLE_SEARCH_PROMPT=1 scripts/test-echo --search-provider parallel
```

This is the existing test launcher and retains its normal backup/settings behavior. Restart without the variable to return to the prior prompt strategy.

## Voice status

The installed MLX source confirms that VoiceDesign does not consume a persistent speaker/reference, whereas Base reference generation does not consume instruction-based emotion. There is no one-argument fix that combines the existing paths. GPU failure prevents an honest local audition of richer reference conditioning, emotion quality or synthesis latency. Existing saved Base voices are not accepted as satisfying the requirement.

No new speaker was frozen, no training started, and no paid compute used. The installed package has no ready Qwen TTS training workflow; custom-speaker training/export and emotional instruction preservation remain feasibility checks from Astra's plan. The next voice step is a GPU listening comparison for one selected identity, not a deployment. The user still needs to select the exact favorite recording; slightly noticeable reactions and speed/quality priority are already recorded.

## Validation and preservation

All **256 backend tests passed**, including new checks for early speech in search-off mode, buffering in automatic search mode, decimal/title boundaries, single reaction delivery, and stable candidate system instructions with final tools disabled. Frontend code was not changed. The benchmark CLI help was checked. Live benchmark, browser playback, rendered-prefix acceptance and voice listening quality remain unverified.

Fresh source/production backup: `local-backups/20261113-035525-680684`; a consistent testing database snapshot was also added there as `testing.sqlite3`. Existing user data/settings/personality were preserved. No commit or push.
