# Echo llama.cpp rework: staged implementation

Update: allocation profiles and an isolated test launcher are implemented. See [testing instructions](TESTING_LLAMA.md). Native setup/validation remains pending; the original notes below describe the initial scaffold.

This branch implements the inference migration foundation from `update-plans/Echo_Sol_Rework_Plan.md`. **It is not a completed production cutover.** The chosen recovered model has not been downloaded, loaded or benchmarked here. The current runtime remains explicitly selected; there is no automatic fallback between runtimes.

## Local audit and blockers

The Mac is an Apple M1 Max, 32 GB RAM, 32 GPU cores, macOS 15.4. Source began at `2c7d8dbcd047b3a8c97c40248408dba0e64a59d8` with existing uncommitted search/context/memory/UI work. Those changes were preserved. Work is on `echo-llamacpp-rework`.

Before migration edits, `scripts/backup` created `local-backups/20261111-070053-237976/`, including the working tree, Git bundle and a consistent database backup using SQLite's backup API. The Desktop Modelfile and available old-model metadata were also copied into its private `legacy-config/` folder. Old weights remain in place; they have not been deleted, moved or duplicated.

`diagnostics/environment.json` records initial source hashes and hardware. `diagnostics/legacy-provenance.json` records the Desktop `FROM qwen3.8:27b`, local manifest/config digests and NVFP4/safetensors metadata. No `echo` manifest was found in default storage. Its running alias/upstream provenance remains unverified. Diagnostics and model files are ignored by Git.

This execution sandbox denies loopback networking, external downloads and process inspection. A listener was visible on 11434, but HTTP access failed; that is not evidence the service is unhealthy. CMake is also missing. Baseline capture, model acquisition, native build/load, runtime tuning, service shutdown and final cutover could not be performed. No performance numbers or production acceptance are claimed.

## Implemented

- Neutral provider events for content, reasoning, tool calls, termination, usage and timings; a bridge preserves the existing app event contract.
- Native llama.cpp chat/SSE support, incremental UTF-8/JSON framing, assembled tool arguments, cancellation by closing the request, incomplete-stream errors and honest missing-usage handling.
- Native template rendering/tokenization and a final 4096-token budget check. Overflow retires complete old pairs in bounded blocks; personality/current evidence/question are never silently truncated.
- Runtime selection in settings and diagnostics. Saved personality survives model alias changes. Legacy inference is retained only for the incomplete baseline/migration stage.
- Preparation resolves and pins exact model revision/publisher SHA-256, downloads only the selected main GGUF, verifies bytes/hash, and builds a pinned llama.cpp commit with Metal in `.tools/`. It does not change live settings or start inference.
- Manifest records repository, revision, filename, size/hash, license, binary hash/version/commit, context and KV settings. Native template hash, launch command and placement evidence are recorded after a successful load.
- Foreground diagnostic serving and app-owned native startup after explicit runtime selection. Port conflicts fail without killing listeners. Shutdown targets only the unreaped child started by this app. Startup logs must confirm Metal and complete GPU layer offload.
- Latency recording retains answers, evidence, raw JSONL, native rendered token IDs/prefix differences, actual cache counters when exposed, one-second memory sampling, local recall timing, summaries and `answers.md`.
- Forty answer-review fixtures with automatic routing/source-ID/protocol/length checks. Factual entailment, uncertainty, corrections and personality remain explicitly unscored until reviewed.
- Mocked tests cover stream framing, usage, errors, cancellation, manifest integrity, process ownership, context overflow and benchmark artifact generation.

## Commands for an unrestricted Mac session

Run from this project. These commands exist; installation and acceptance have not occurred.

Capture the old baseline while available:

```sh
./scripts/benchmark-rework --runtime ollama --runs 30 --turns 100
```

Keep the normal search/audio stack unchanged. This initial synthetic/fixed-evidence suite does not replace live-search or speech acceptance.

Install CMake if needed, then prepare artifacts:

```sh
brew install cmake
./scripts/prepare-llama
```

The selected repository is `Joakimpalm-Zen/Qwen3.8-27B-GSQ-RCO-IQ3_S-recovered-GGUF`; the only weight downloaded is `Qwen3.8-27B-GSQ-RCO-IQ3_S-recovered.gguf`. Full revisions are resolved once and written to `~/Library/Application Support/InnerMonologue/llamacpp-manifest.json`. Optional `--model-revision FULL_SHA --runtime-commit FULL_SHA` pins a repeat install explicitly. Preserve an existing manifest/build before preparing a replacement; the script refuses silent overwrite.

After baseline capture, stop/unload Ollama using verified service ownership. Confirm its old weights are no longer resident. Do not load both large models together. Then start the candidate in a separate terminal:

```sh
./scripts/llama-serve
```

This uses 127.0.0.1:8081, alias `echo`, 4096 context, parallel 1, full GPU offload, flash attention, Q8 K/V, batch 512, microbatch 256, bounded 512 MiB host cache, native Jinja template and `enable_thinking=false`. Invalid hashes, unsupported flags, missing template or unconfirmed Metal placement stop startup. Log: `~/Library/Application Support/InnerMonologue/llamacpp.log`. Ctrl+C stops its child.

Run the same initial suite:

```sh
./scripts/benchmark-rework --runtime llamacpp --runs 30 --turns 100
```

Results are private in `benchmark-results/`. Metadata includes the artifact manifest. Raw runs retain answers, sources, timings/cache counters and rendered tokens. `answers.md` supports review. A common rendered prefix is potential reuse, not an observed cache hit. Missing counters remain unsupported telemetry. Memory counters are system-wide; RSS is not physical/Metal footprint. Initial requests are separated from later requests; resident-model results do not establish cold-load latency.

Initial live-search comparison without changing production settings:

```sh
PYTHONPATH=backend:scripts .venv/bin/python scripts/benchmark_search.py --runtime llamacpp --quick
```

Live-search results differ over time; keep them separate from fixed evidence. Legacy lifecycle/unload diagnostics are intentionally unavailable for llama.cpp.

## Remaining release work

No promotion/uninstall command is provided yet: native acceptance has not run. A settings change is not release approval.

Collect the missing baseline; inspect tokenizer/template, non-thinking behavior, allocations and corruption; compare Q8 KV with F16 at 4096; demonstrate cache reuse on successive turns; review the 40-case critical suite with extra seeds when needed; complete Astra's latency, grounding, rollover, cancellation, live-search, memory-pressure and full-stack speech gates. Initial scripts do not cover the entire prescribed workload matrix, cold-load controls or physical footprint attribution.

Then implement/test remaining context epochs, memory provenance/corrections, optional semantic routing, evidence/citation enforcement, and the browser-independent episode/task/audio lifecycle. These were not combined with the initial inference comparison. Speech models and search service were preserved. Browser-closed speech, device handoff, boot recovery and barge-in acceptance remain outstanding.

After acceptance, explicitly select llama.cpp, preserve new chats, remove the legacy provider and baseline-only runtime branches from production, disable/uninstall Ollama and autostart using verified ownership, archive recovery material offline, and prove restart with Ollama absent. The launcher can manage the native child after settings select it. Stop standalone `llama-serve` before app-managed startup to avoid a deliberate port conflict.

| Measurement | Existing runtime | Selected recovered model / llama.cpp |
|---|---|---|
| First text median / p95 | Blocked: live connection unavailable | Pending native installation |
| Searched first answer / completion | Not measured in this change | Pending live-search comparison |
| Evaluated / reused tokens | Pending baseline | Adapter ready; native evidence pending |
| Footprint / new pageouts | Pending workload timeline | Pending full-stack run |
| Grounding / personality | Pending blind comparison | Fixtures ready; review pending |
| Browser-closed voice / restart | Outstanding | Outstanding |

## Recovery

No production data migration or runtime selection was performed. The pre-edit backup preserves pre-existing source changes and the database snapshot. Inspect/extract its working-tree archive into a separate directory for source comparisons. Normal code/runtime rollback must retain the current production database: restoring the old snapshot over newer chats loses them. The database snapshot is disaster recovery only.

For a later native rollback, stop only the managed child, restore a previously validated native manifest/build/prompt, and keep new conversations. Do not automatically revert to Ollama. Keep old weights offline until the user explicitly permits deletion.

References: [llama.cpp server API](https://raw.githubusercontent.com/ggml-org/llama.cpp/master/tools/server/README.md), [selected recovered checkpoint](https://huggingface.co/Joakimpalm-Zen/Qwen3.8-27B-GSQ-RCO-IQ3_S-recovered-GGUF). Publisher claims and compatibility require local validation.
