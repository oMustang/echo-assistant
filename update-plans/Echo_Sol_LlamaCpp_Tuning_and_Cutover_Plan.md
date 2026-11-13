# Echo: llama.cpp tuning and production cutover — handoff to Sol

Written 11 November 2026. Follow this alongside `Echo_Sol_Rework_Plan.md`. This document supplies the next implementation sequence and decisions for the newly supplied llama.cpp preset. It does not certify performance or supersede the original grounding, memory, personality and voice requirements.

## Required outcome

Run Echo on native llama.cpp/Metal using the user-selected recovered model, tune it using measured comparisons, and complete production cutover with Ollama removed from the active application and its autostart disabled. Preserve chats, saved personality, preferences and explicit memories. Finish the work; do not stop at another provider scaffold or call mocked tests a successful migration.

Selected repository: `Joakimpalm-Zen/Qwen3.8-27B-GSQ-RCO-IQ3_S-recovered-GGUF`.
Selected weight: `Qwen3.8-27B-GSQ-RCO-IQ3_S-recovered.gguf`.

Do not silently switch to an Unsloth Q4, uncensored/abliterated checkpoint, original GSQ or smaller model. An Unsloth Q4 is an optional quality control only if the selected checkpoint has a demonstrated unresolved problem. Choose and verify its exact repository, revision, file and template before any such comparison. Uncensoring is not evidence of better personality or accuracy.

## 1. Resume the existing implementation

Project: `/Users/dashspencer/Desktop/inner-monologue`.
Branch at handoff: `echo-llamacpp-rework`; source includes pre-existing uncommitted work. Inspect status and applicable instructions before editing. Preserve those changes and continue this branch unless isolation requires another branch.

Read:
- `update-plans/Echo_Sol_Rework_Plan.md`
- `docs/LLAMACPP_MIGRATION.md`
- `diagnostics/rework-status.json` and `diagnostics/environment.json`
- `backend/im/providers/{base,llamacpp,factory}.py`, `backend/im/runtime.py`
- `scripts/prepare_llama.py`, `scripts/benchmark_latency.py`, `scripts/benchmark_quality.py`

Implemented: native SSE adapter, runtime manifest/download/build preparation, managed child lifecycle, native tokenizer checks, latency/cache recorder and 40 single-turn quality fixtures. Recorded verification: 134 automated tests and frontend build passed. These are primarily mocked integration checks, not model acceptance.

Native model download, live baseline, native load, tuning and promotion have not happened. Production still defaults to Ollama. Two private backups exist under `local-backups/20261111-070053-237976` and `local-backups/20261111-071914-599708`; the first SQLite backup passed integrity checking and contains 64 messages. Inspect current state rather than assuming these counts are still current.

The prior session could not access loopback services, download files or inspect processes. CMake was missing. Recheck capabilities in the new session. Do not interpret a sandbox connection failure as a broken service. If restrictions persist, state the exact blocked operation and continue independent source work; do not bypass restrictions or falsely mark native validation complete.

Hardware observed: M1 Max, 32 GB unified RAM, 32 GPU cores, macOS 15.4. A report of fitting into 16 GB NVIDIA VRAM is a hypothesis for this machine, not a measured Mac budget.

## 2. Decisions on the supplied preset

| Setting or suggestion | Required implementation decision |
|---|---|
| GGUF/native llama.cpp | Proceed with selected recovered checkpoint. |
| All GPU layers, flash attention, parallel 1 | Retain; verify actual Metal placement and allocations. |
| mmap | Record effective loading mode; make it an explicit supported profile field. Begin with mmap if supported by pinned binary. Do not add mlock/wired-memory overrides. |
| Batch 256, microbatch 256 | Compare with current 512/256. Do not declare 256 universally faster. |
| Q8 K/V | Initial candidate. Compare against F16 at 4096 before reducing precision further. |
| Q4 K/V | Conditional memory experiment after Q8 baseline. Measure quality/recall and latency; never silently enable. |
| 64k context | Later capacity test, after 8k/16k/32k. Distinguish configured capacity from occupied prompt. |
| One resident model | Enforce one large answer model. Dedicated serving already meets this without router-only models-max. |
| Vision projector | Omit for text/voice acceptance. Add only when image input becomes an explicit feature. |
| MTP, two draft tokens | Optional last-stage decode experiment with a compatible, verified draft artifact and pinned runtime support. |
| Medium reasoning | Do not copy. Ordinary Echo voice replies remain non-thinking. Verify the model/template honors this. |
| Temperature 1 and other sampling values | Do not copy as a bundle. Keep sampling fixed during runtime comparisons; tune personality afterward. |
| Sleep after 3600 seconds | Optional after restart/resume tests. Unloads weights/cache and adds reload delay to the next request. |
| Uncensored/abliterated model | No change without a demonstrated behavioral need and explicit model decision. |

The statement that total memory is always identical at empty/full context is not an acceptance assumption. A KV allocation can reserve capacity at load while other buffers, checkpoints, prompt caches and page residency still vary. Sample actual memory through load, prefill, generation, idle and rollover.

## 3. Capture the old deployment and prepare artifacts

1. Run `./scripts/backup` again before touching live settings. Use SQLite backup, not copying a live database file. Record source revision plus dirty-file hashes.
2. Capture running model metadata, storage/configuration, template, settings and speech versions. Desktop Modelfile currently refers to `qwen3.8:27b`; local metadata says NVFP4/safetensors. The running `echo` alias was not located in default manifests. Resolve its actual storage if possible; record uncertainty without blocking the identified new model.
3. Run the old baseline once, retaining full local answer output:
   ```sh
   ./scripts/benchmark-rework --runtime ollama --runs 30 --turns 100
   ```
   Review failure counts; a script finishing is not proof all requests succeeded. Capture a small live-search and full-speech baseline separately.
4. Install CMake if absent using the normal supported installation path. Run `./scripts/prepare-llama`. It resolves/pins revisions, verifies model SHA-256/size and builds native Metal. Review the script against the actual publisher metadata and binary help; repair compatibility problems rather than substituting a different model. Preserve the publisher card/license and RECOVERY metadata locally.
5. Verify exact model/binary identity, template hash, architecture, context and requested flags. Do not download vision/draft weights yet.
6. Once baseline is recorded, unload and stop Ollama using verified process/service ownership. Preserve old weights/config offline. Ensure no duplicate large-model residency before native testing.
7. Run `./scripts/llama-serve`; inspect the current startup log for full Metal placement, KV/recurrent-state allocations and any fallback. Run plain/streamed answer, evidence, non-thinking and cancellation smoke tests before long benchmarks.

Do not uninstall the old application before the native candidate passes the release gates, but do not leave the old daemon running during comparisons.

## 4. Make configuration genuinely profile-driven

The existing scaffold hardcodes 4096 and batch 512/256 in multiple places. Editing only the manifest will not implement context expansion.

Add a validated profile schema and make these fields authoritative across launch, application settings, provider token budget, benchmarks and diagnostics:
- context capacity and output reserve;
- batch and microbatch sizes;
- K/V cache types;
- bounded host prompt-cache MiB;
- loading mode;
- thinking policy and sampling settings;
- optional idle sleep and speculative mode, disabled initially.

Keep model identity/hashes separate from experimental tuning profiles. Retain immutable copies of every tested configuration; write results with profile hash, source hashes, model/binary/template identity and exact launch command.

Update `runtime.load_manifest`, `runtime.command`, `LlamaCpp.fit_context`, app settings validation and benchmark code together. Validate positive supported values, microbatch <= batch, sufficient input/output room and the actual served context from `/props`. Prevent a setting from advertising a context size the server did not load. Require controlled restart for allocation-changing settings; never mutate them halfway through a turn.

Audit the tokenizer path: `/apply-template` plus `/tokenize` must reflect production template options and special-token handling. Compare rendered counts with native response/log counts. Do not call input-to-input prefix length an observed cache hit.

The current compact context path substitutes original user text for prior submitted evidence packets. Preserve its existing behavior as a named control, then implement a stable-packet/epoch path for cache experiments. Old packets must remain byte-stable within an epoch; retire complete pairs at explicit boundaries. Never silently rewrite the saved personality.

## 5. Initial controlled comparison at 4096

Keep speech/search versions fixed. Begin with no vision, no speculative decoding, non-thinking, one slot, full Metal offload and 512 MiB host prompt-cache cap.

Run these profiles sequentially, one large model resident at a time:

| Profile | K / V | Batch / microbatch | Purpose |
|---|---|---|---|
| A | Q8 / Q8 | 512 / 256 | Current proposed starting point |
| B | F16 / F16 | 512 / 256 | Cache-precision quality/reference control |
| C | Q8 / Q8 | 256 / 256 | Test supplied preset's batch recommendation |

Use identical inputs, fixed evidence, personality and sampling. Keep cold load, cold resident-model prefill, repeated-prompt diagnostic and actual append-only conversation separate. At least 30 measured requests per selected scenario in the acceptance run; smaller smoke runs may reject broken profiles early.

Run:
```sh
./scripts/benchmark-rework --runtime llamacpp --runs 30 --turns 100
```

Extend the harness before claiming full coverage: current single-turn fixtures and synthetic groups do not cover all original-plan gates. Add 512/1024/2048/near-budget native-token input cases, interrupted turns, real conversation switching, corrected recall, retrieval failures/conflicts, and live-search/speech sequences. Include request IDs, stage times, evaluated/reused tokens and reasoning counts. Report unsupported counters as unavailable, never zero.

For each profile report first visible text, short-answer completion, prefill/decode rates, first audio, cache behavior, memory footprint/pressure and swap/pageout deltas. Preserve full answers and source evidence locally. Keep measurement overhead visible; provider tokenization calls contribute to real end-to-end latency.

Choose batch configuration by measured latency and memory, with no material quality regression. If results are indistinguishable, retain the simpler existing configuration. If no profile meets targets, identify the measured bottleneck before changing checkpoint.

## 6. Expand context without expanding every prompt

Once 4096 is understood, test 8192, 16384, 32768 and then 65536 only while headroom permits. Use the winning batch profile and Q8 first.

At each capacity run:
1. The same short prompt with the same content to isolate allocation/capacity effects.
2. Increasing occupied histories to isolate actual prefill and recall cost.
3. Warm append-only turns and a deliberate cache-loss/reload case.
4. Early-fact recall, later correction and retrieval after rollover.
5. Normal browser, Docker/search and audio loaded; sample memory during workload and idle.

A larger configured window is not an instruction to send the full archive. Keep an active working set of task, recent turns, relevant user facts and necessary current evidence. Persistence and retrieval remain local; no foreground LLM summary at rollover.

Select the smallest tested capacity that delivers acceptable continuity, latency and memory headroom. Do not leave 4096 as a permanent arbitrary ceiling, and do not promote 64k solely because the server starts.

If Q8 memory prevents the useful target capacity, compare Q5 or an explicitly documented asymmetric profile, then Q4 K/V as a separate experiment at the same capacity and occupied inputs. Confirm backend support and actual allocation; recurrent state may not share the KV precision. Repeat grounding, correction and long-distance recall checks. Reject memory savings that materially degrade Echo's behavior.

## 7. Optional optimizations after a stable candidate

MTP: verify exact draft compatibility, license/revision/hash and runtime flags before download. Start with two draft tokens as suggested, compare disabled/enabled at the same prompt/cache conditions, record acceptance rate if exposed, total first-text/completion latency and extra memory. Retain only a demonstrated net benefit. Faster decoding alone does not repair slow prefill.

Idle sleep: optionally test 3600 seconds after the assistant lifecycle is stable. Verify real sleeping state, automatic wake, first reply after wake, memory release and reconnect behavior. Show a truthful waking state; do not count it as first answer. Keep sleep disabled if its wake delay conflicts with the user's availability priority.

Sampling: after runtime selection, compare a small set of settings using the saved personality and reviewed answers. Keep ordinary voice non-thinking. Do not assume the commenter's temperature/top-p combination is optimal for this checkpoint.

Vision: separate future feature. It requires the correct projector, image API/UI handling and additional memory/latency tests; do not install it merely because it appears in the example preset.

## 8. Complete application correctness and voice requirements

Use the original plan's implementation requirements, with measured regression checks after each group:
- Durable memory provenance, explicit corrections/supersession, deletion and deduplication; prevent hypothetical/quoted text from becoming verified personal facts. Atomic, coalesced exports must not block replies or lose SQLite commits.
- Stable context epochs; preserve current question/essential evidence and task state. Expose rollover and actual prompt changes in diagnostics.
- Deterministic routing fast paths plus an optional bounded semantic router only where evaluation justifies it. Never route through the answer cache slot with a different system prompt without measuring its impact.
- Validate source identifiers before display/speech; evaluate support using fixtures and review. A repeated unexpected tool request must end in a bounded grounded response or honest limitation, not a blank successful reply.
- Persistent assistant identity and automatic internal episodes; task state separate from transcript. Normal spoken interaction must work with the browser closed. Support deliberate activation, cancellation/barge-in, generated-versus-played tracking and duplicate-message suppression.
- Restart/reconnect preserves saved facts and unfinished tasks without replaying old speech. Keep remote/pocket transport out of production until authenticated transport decisions and mocked handoff tests are complete.

Maintain Qwen3-ASR and Kokoro for the initial comparison. Optimize overlap only after measuring actual speech-stage latency; protect against late audio from cancelled turns.

## 9. Release gates and decision record

Apply the original plan's targets, reporting actual results and exceptions explicitly:
- Zero critical fabricated fixture facts/source IDs, false successful actions or capability denials in the critical suite.
- Zero blank successful replies, duplicate speech or spoken protocol.
- >=95% labeled routing/grounding checks; >=90% default-style/length compliance, plus blind human review of answer samples. Automatic word counts are not personality or entailment scoring.
- Local persistence/recall p95 target <50 ms; no foreground LLM summaries.
- Warm direct first visible text target <=1 s median / <=2 s p95.
- Searched first answer target <=3 s median; short text completion <=4 s median. Three-second complete searched replies remain a stretch goal.
- Rollover first-text p95 target <=3 s, without recurring 10–15-second stalls.
- No sustained workload-attributable pageouts or yellow/red pressure; prefer inference footprint <=18 GiB with the real stack loaded. RSS alone cannot establish this gate.
- At least 100 turns through multiple rollovers, interruptions, topic changes, corrections and task resumption; browser-closed speech and service restart accepted.

Separate correctness blockers from performance targets. A missed target requires a measured explanation and an explicit decision; do not silently relax targets or mark a failed gate passed. Propose optional smaller-model/remote controls only if selected-model tuning cannot meet the requirement. Do not change the chosen default without the user's decision.

## 10. Production cutover and Ollama removal

Implement an explicit cutover command after the candidate is validated; this command does not exist yet. It must:
1. Verify the accepted profile matches exact model/binary/template/config hashes and the recorded review results.
2. Back up current settings/source/database; stop active turns cleanly and preserve new chats.
3. Stop standalone diagnostic serving before app-managed startup. Persist llama.cpp and the accepted profile as the production configuration.
4. Start Echo and verify model identity, served capacity, direct answer, search follow-up, saved-memory recall, speech and cancellation.
5. Remove Ollama provider/default/factory branches and all production setup/start/stop/doctor/UI dependencies. Move necessary old-baseline tooling to an explicitly offline migration archive rather than keeping a fallback.
6. Inspect actual installation ownership: app, Homebrew service, launch agents/login items and custom daemons. Disable autostart, stop verified Ollama processes and uninstall the application/service. Do not kill unrelated listeners or delete model weights. Preserve old weights/config in a documented offline archive outside active discovery paths.
7. Restart the machine/service and prove Echo works with no Ollama process, port-11434 dependency, health check or automatic fallback. Verify browser-closed spoken interaction and no replayed audio.

The user has requested the migration and removal; do not repeatedly ask permission for already authorized reversible implementation steps. Follow the environment's actual execution/approval restrictions. If a specific action is blocked, report it accurately rather than claiming cutover.

Rollback selects a previously validated llama.cpp build/model/profile/prompt and keeps the latest database. Never restore an old DB over new conversations to revert runtime code. The pre-migration archive is disaster recovery, not automatic authorization to redeploy Ollama as the completed product.

## 11. Deliverables before reporting completion

- Runnable implementation and current tests/build results.
- Verified model/runtime/profile manifests and reproducible commands.
- Raw measured runs, answers, evidence, quality review, cache-token evidence and timed memory samples.
- Before/after table with first text, completion, first audio, rollover, memory and failure counts.
- A short explanation of chosen context/KV/batch settings and why rejected alternatives lost.
- Production restart/voice evidence with Ollama absent, archived recovery location, and native rollback instructions.
- Updated `docs/LLAMACPP_MIGRATION.md`, README and diagnostics status. Remove obsolete staged/blocked claims only when their underlying conditions are actually resolved.

## References and verification

Recheck against the pinned build's help and source before using flags; an INI preset from a different version/backend is not an executable specification for this Mac.

- llama.cpp server API/options, cache and idle sleep: https://raw.githubusercontent.com/ggml-org/llama.cpp/master/tools/server/README.md
- Selected recovered checkpoint and publisher artifacts: https://huggingface.co/Joakimpalm-Zen/Qwen3.8-27B-GSQ-RCO-IQ3_S-recovered-GGUF
- Original detailed requirements and researched sources: `Echo_Sol_Rework_Plan.md`

The supplied comment is useful experimental input. Its GPU fit, personality and capability statements are anecdotal until reproduced on this workload.
