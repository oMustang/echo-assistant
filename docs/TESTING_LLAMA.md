# Start testing native Echo

Native installation has not run in the Codex sandbox: downloads and loopback access are denied, and CMake is missing. The launcher below performs setup when run from your normal Mac Terminal. Production cutover and Ollama uninstallation remain pending native validation.

## First run

Close the existing Echo app if running (port 8765 must be free). Keep Ollama available for the initial baseline. Double-click `Test Echo.command` in the project folder, or run:

```sh
cd ~/Desktop/inner-monologue
./scripts/test-echo --prepare
```

This backs up the project/database, installs CMake through Homebrew if missing, downloads the selected recovered GGUF with publisher hash verification, builds a pinned native Metal runtime, and records a small old-runtime baseline plus the 40-case review. This can take time. These baseline results still require review; they are not release approval.

If the command reports Ollama is still reachable, quit the Ollama app and stop its service if you configured one, then rerun the same command. A baseline marker avoids repeating the initial capture. The script does not kill processes of unknown ownership. If baseline capture cannot run, `--skip-baseline` is an explicit testing-only escape; it does not satisfy migration acceptance.

The launcher copies the production database once into `~/Library/Application Support/InnerMonologue/testing/` and selects llama.cpp there. Your personality/preferences and existing transcript are available in that snapshot. New test chats stay in that directory; subsequent launches preserve them. Production settings are not changed. The app opens at http://127.0.0.1:8765. Ctrl+C stops this app and its managed inference child.

No alternative checkpoint, vision projector or MTP draft is downloaded. The selected recovered model remains the intended target.

## Compare profiles

Stop the current test session with Ctrl+C before selecting another profile:

```sh
./scripts/test-echo --profile q8-4096
./scripts/test-echo --profile f16-4096
./scripts/test-echo --profile q8-4096-b256
```

The third profile tests Reddit's 256/256 batch/microbatch recommendation against the default 512/256. Profiles explicitly set mmap, full GPU placement, flash attention, one slot, bounded 512 MiB host prompt cache and non-thinking. Idle sleep remains disabled.

After the initial profiles pass, capacities are available as `q8-8192`, `q8-16384`, `q8-32768`, `q8-65536`. Conditional Q4 experiments are `q4-32768` and `q4-65536`. Availability in the CLI is not a claim these fit or meet quality gates. Increase capacity sequentially while checking memory pressure. The ordinary context builder still bounds its working prompt to approximately 7000 estimated tokens; capacity profiles do not yet provide a filled-64k workload. The full occupied-context benchmark and remaining episode/voice architecture still need implementation.

Every tested profile is saved by configuration hash under `testing/profiles/`. Model/binary identities stay pinned. App startup checks saved versus requested capacity, and native readiness checks served capacity plus Metal placement.

To benchmark the active test session in another Terminal:

```sh
cd ~/Desktop/inner-monologue
IM_DATA_DIR="$HOME/Library/Application Support/InnerMonologue/testing" ./scripts/benchmark-rework --runtime llamacpp --runs 30 --turns 100
```

Results live in `benchmark-results/`. Review answers, actual cache counters, failures and pressure/pageout measurements. Before approving a profile, exercise greetings, real search plus follow-up, explicit saved memory and correction, interruption, and a restart. Full speech/physical footprint and blind quality review remain required; mocked tests do not establish those results.

## Questions for the Reddit commenter

1. Which GPU, OS, exact llama.cpp commit/fork and exact model download/revision produced the result?
2. What does “ASCII condensed” mean here: a specific checkpoint, quantization, or preprocessing method?
3. Was 64k just allocated capacity, or did you actually fill it? What were prefill tokens/sec and first-answer latency for an occupied long prompt and a subsequent cached turn?
4. Can you share startup allocation logs and total GPU/host memory while vision and MTP are active? Does the 16 GB figure include projector, draft and all caches?
5. What draft artifact does MTP use, what acceptance rate do you observe, and how do latency/memory compare with MTP disabled?
6. Have you compared Q4 versus Q8 KV on factual extraction, corrections and long-distance recall using identical inputs?
7. Is personality/continuity coming from the model alone, or from a particular frontend, summary/compaction method and system prompt?

These answers would improve our experiments; none is required to start the selected-model test.
