# Echo rework: implementation plan for Codex Sol
Revised 11 November 2026: user-selected recovered GSQ model, mandatory Ollama removal, cache-first optimization and voice-first architecture. Priority: response latency, factual grounding, then preservation of Echo's voice.

## Decision and scope

**Required outcome: use the user's selected recovered model with native llama.cpp/Metal, replacing Ollama for Echo text inference.** Model repository: **Joakimpalm-Zen/Qwen3.8-27B-GSQ-RCO-IQ3_S-recovered-GGUF**. Target file: **Qwen3.8-27B-GSQ-RCO-IQ3_S-recovered.gguf** [P16]. Keep **4096 context** for controlled diagnosis. This decision supersedes the earlier open model competition: implement and optimize this model first. Do not delay the migration for a broad model tournament or silently substitute the original GSQ, Bonsai, Swift, ByteShape, or a smaller model.

The recovered model is the intended production default, subject to the release gates below. Comparison checkpoints are optional diagnostic controls if a concrete regression needs investigation. A failed gate requires a measured explanation and repair; any proposed change to the user's chosen model must be presented explicitly, not silently deployed.

This is a researched implementation specification, not a claim that any candidate has been benchmarked on Dash's Mac. The selected model must pass local validation before production cutover; the destination runtime is llama.cpp. Capture the existing baseline and configuration backup first, then stop Ollama for migration. Once llama.cpp passes acceptance, remove Ollama from Echo setup, start, stop, doctor, settings, dependencies and production code; uninstall the Ollama application/service and disable its autostart. Preserve old weights/configuration as an offline recovery archive until explicitly disposable. Do not leave an automatic Ollama fallback or an indefinitely running old daemon. If the candidate fails, report the migration blocker and continue fixing llama.cpp; do not call a retained Ollama deployment the completed rework.

Keep the current speech models and search service during the first inference comparison. Keep the UI only as a temporary diagnostic console; production must operate without a browser, typing or selecting conversations. Do not enlarge context, add a second resident large model, change audio and rewrite retrieval simultaneously. Those changes would conceal the cause of an improvement or regression.

The user wants a capable conversational assistant, not a coding benchmark winner. A faster wrong answer fails.

## 1. Corrections to our earlier approach

1. **We failed to establish model provenance.** The actual API reports `echo`, 27.8B, `nvfp4`, safetensors, `runner: mlx`, and architecture `qwen3_5`. This proves the reported format/backend; it does not prove the precise upstream checkpoint. Qwen3.8 builds reuse the architecture family. A build-plan label and a self-referencing `FROM echo:latest` are not identification.
2. **We treated symptoms as causes.** High prompt-processing time does not distinguish a cold prompt, invalidated cache, recurrent-state replay, memory pressure, backend kernels or queue contention.
3. **We conflated three different operations:** saving conversation text; rebuilding a bounded prompt; and swapping physical memory to disk. The first can be cheap while the second triggers expensive inference.
4. **We did not measure cache reuse properly.** The available benchmark hardcodes `cache_status: unknown`, excludes audio/live search, repeats short synthetic cases, and throws away generated answer text. It cannot establish end-to-end search speed or personality quality.
5. **The rules-only routing replacement traded away semantic capability.** It is fast but cannot reliably interpret all follow-ups, unfamiliar entities and complex requests. Restore an optional semantic route without forcing a slow routing call on every greeting.
6. **Prompt instructions alone are not enforcement.** Telling a model not to hallucinate cannot guarantee grounded citations or true capability statements. The application must carry explicit evidence state, validate identifiers, and test actual outputs.
7. **A larger context window is not a speed optimization by itself.** It may defer rollover but increase memory and uncached work. Keep 4096 for diagnosis.
8. **Do not replace one unsupported certainty with another.** “Ollama is the problem,” “IQ3 equals BF16,” and “128k will fit comfortably” are hypotheses or scoped claims, not established facts about this machine.

## 2. What the supplied threads and additional research contribute

Read the public post bodies and visible comments. Reddit may hide collapsed/deleted replies, and relative dates/crawl labels can disagree; this is not a complete archived comment export. Reddit is used to discover experiments. Runtime/model claims below are checked against primary sources.

| Reading | Useful observation | Consequence for Echo |
|---|---|---|
| Supplied prompt-processing thread [R1] | Users discuss large prefill and cache reuse. One suggests matching cache RAM to context size. | Inspect rendered prompts; **do not copy that numerical advice**. Cache RAM is measured in MiB, context in tokens [P7]. |
| Supplied M5 Ultra agent thread [R2] | Reports conflict on frontier replacement and long-context reliability; several advise testing the workload first. | A hypothetical much larger Mac does not establish performance on this 32 GB machine. Keep cloud escalation optional. |
| Supplied Bonsai thread [R3] | A commenter reports substantially more memory headroom but weaker extraction/reliability than a Q3 comparison on an NVIDIA system. | Include multi-turn grounding and extraction tests; do not transplant those throughput numbers to Apple hardware. |
| Supplied pocket-assistant thread [R4] | Creator describes a streaming speech pipeline backed by RTX Pro hardware and DeepSeek V4, with reported rapid response starts. | Borrow stage overlap and cancellation, not the hardware-specific 500 ms expectation. The post's final speech-stage label appears inconsistent; do not use it as installation guidance. |
| Recent prefill discussion [R5] | Dynamic prefixes and oversized agent context are suspected; commenters ask for profiling. | Capture the actual prompt difference rather than assuming timestamps are responsible. |
| M1 Max 32 GB comparison [R6] | One user's small test reports faster prefill with llama.cpp but faster decoding with MLX. | Choose on total Echo latency, not brand reputation or one tokens/sec number. |
| Flash-Next on a Mac report [R7] | Acceptable decoding coexists with very slow prefill under an offload-heavy configuration. | Avoid a giant partly offloaded model as the first fix. |

Additional application reference: WandaVision [P12] separates model tiers and has loop/admission handling. Borrow these boundaries where useful; importing an entire agent framework would add complexity Echo does not currently need.

## 3. Selected model and bounded diagnostic controls

Use the recovered model specified above. Its card reports an approximately 11.8 GB file with retrained quantization scales and unchanged integer codes. It labels the release a research artifact, outside its reference fidelity threshold; quality equivalence is not established [P16]. This is a known limitation to test, not a reason to override the user's choice. Weight-file size is not total RAM usage.

| Model | Role | When to run |
|---|---|---|
| **User-selected recovered GSQ IQ3_S** | **Implementation target and intended default** | First and throughout all tuning and acceptance |
| Existing Echo NVFP4 / Ollama→MLX | Pre-migration behavioral baseline | Once before unloading; exact upstream identity may remain unresolved |
| Original ISTA GSQ IQ3_S [P2] | Isolate the effect of scale recovery | Only if recovered-specific quality or runtime behavior needs diagnosis |
| ByteShape ShapeLearn IQ4_XS [P17] or conventional Q4 [P1] | Quality reference | Only if grounding/personality failures persist after prompt/template repairs |
| Supported smaller-parameter model | Prefill compute control | Only if measured latency remains above target after cache/memory fixes |

Bonsai and Swift are deferred research, not installation dependencies. Do not download or load several large models unnecessarily. Any control must use the same task fixtures, evidence, sampling policy, runtime and context wherever compatible. Load only one large answer model at a time.

### 3.1 Pin and verify the selected artifact

1. Resolve the exact repository revision and file listing from [P16]. Download the named main GGUF, not a similarly named original, UD quant or draft file.
2. Record repository, full revision, filename, actual byte length, SHA-256, license, native template hash and runtime commit in the model manifest. Compare the hash to the pinned publisher metadata/RECOVERY.json where supplied; never treat an alias as identity.
3. Keep the full repository ID visible in diagnostics even if the API uses the friendly alias 'echo'.
4. Do not initially download/load the optional MTP draft or vision projector. Echo's first benchmark is text-only with no speculative decoding.
5. Run tokenizer/template, plain answer, streamed answer, tool/evidence and cancellation smoke tests. Inspect logs for Metal placement and actual allocations. Reject silent CPU fallback or corrupt output.
6. Persist the verified model configuration so restarting Echo cannot accidentally select the previous alias or a different quant.

## 4. Audit the actual installed app first

The workspace inspected for this plan is an available snapshot, not proof of the currently installed Mac version. Sol must compare hashes/commits on the Mac before applying edits.

Observed in this snapshot:

- `backend/im/providers/ollama.py` sends `think: false`. Its old `decide_search()` still exists and alters the system prompt, but the current answer path does not call it.
- `backend/im/providers/search_policy.py::answer_turn` currently uses rules routing and one answer-model request. Old constants/docstrings still describe the earlier two-call architecture. Clean up or explicitly version these paths.
- `backend/im/context.py::build_context` uses character estimates, reserves 512 tokens in addition to output, and applies a 7000-token upper cap. It drops retained history in blocks. That reduces rollover frequency but does not preserve a prefix across rollover.
- Evidence-bearing user packets are already persisted. Preserve this useful behavior instead of rebuilding prior evidence on every follow-up.
- `backend/im/memory.py` already implements FTS recall and an explicit-memory Markdown export. It is not doing an LLM summary. The export rewrites the saved-memory file synchronously on explicit saves.
- `backend/im/app.py` performs recall before generation timing starts. Include that stage in true end-to-end timing.
- `scripts/benchmark_latency.py` discards generated text and does not emulate the full live conversation/state-persistence path.

Deliver `diagnostics/environment.json` containing chip/GPU cores, RAM, macOS, runtime executable path/version, application revision, model identifiers/digests, template hash, context/output settings, KV types and speech versions. Do not include credentials.

Resolve Echo provenance using the actual Desktop Modelfile and running server's real storage/configuration. If the FROM field is another alias, follow the chain; if it is a content hash, inspect corresponding metadata. Record uncertainty where a reliable upstream match is unavailable. Do not let this block benchmarking a separately identified new checkpoint.

Back up the application database using SQLite's backup API, saved prompts/settings, and existing runtime configuration. Preserve production chat and memory data. Create an isolated benchmark database and branch.

## 5. Repair measurement before tuning the selected model

Create provider-neutral telemetry and extend the benchmark to capture:

- Turn acceptance, memory lookup, routing, retrieval discovery, page fetch, context assembly, queue wait, provider start, first visible answer, answer completion, first audio and audio completion.
- Rendered input token count, actually evaluated input tokens, reused tokens if exposed, output/reasoning counts, truncation and finish reason.
- Cache status: observed reuse / observed miss / unsupported telemetry. Never infer a hit solely from speed or substitute a fabricated count.
- Model, quant, runtime commit, template hash, settings and request ID per run.
- Full generated answer and selected evidence for synthetic/local benchmark review. Keep private diagnostic prompts local; share only an intentional export.
- Machine memory pressure, process footprint, compression, swap/pageout deltas sampled during the run and after idle. Sample at ~1 second intervals. Old swap usage and an idle screenshot do not prove active swapping or a leak.

Add `answers.md`, raw JSONL, a timing summary, memory samples and a reproducibility manifest. Use one monotonic clock for app spans and document provider timing semantics. Do not sum overlapping audio stages as though they were sequential.

Use server logs/native statistics when the OpenAI-compatible response lacks cache counters. Correlate logs to requests. Keep a runtime-only native test to validate cache counters before wiring them into the UI. Render and tokenize the same template that production uses; a message JSON hash alone is insufficient.

Test cold load separately from cold prefill with weights already resident. Save warmup results, but exclude them only from explicitly warm summaries. Use actual successive turns, not only repeated identical prompts.

Acceptance: Sol can show answer text, token-prefix differences, cache evidence and timed memory movement for a slow turn. “Cache unknown” is an honest compatibility state, but insufficient to sign off a caching fix.

## 6. Replace Ollama with llama.cpp

Introduce a small interface in `backend/im/providers/base.py`: capabilities, health, tokenizer/template inspection where available, streaming answer, cancellation and normalized usage/timings. Implement `llamacpp.py`. Use `ollama.py` only for the baseline/migration stage; remove it from the production path at cutover. Preserve previous source in version history rather than a silent runtime fallback. MLX-based speech models may remain; this instruction changes text inference, not the speech stack.

Normalize stream events for content, reasoning, tool requests, terminal status and errors. Handle chunk-split UTF-8/JSON, cancellation, missing final usage and length termination. Do not force llama.cpp through an Ollama-specific response schema.

Add runtime/model settings, a model manifest and explicit launch/stop/doctor support. Preserve app port 8765 and search port 8888; use localhost 8081 for the test inference server. Manage only processes started by this app, recording PID plus identity. Diagnose port conflicts; do not kill unrelated listeners.

Illustrative baseline command, to be checked against the pinned binary's help before use:

```bash
llama-server \
  -m "/absolute/path/to/Qwen3.8-27B-GSQ-RCO-IQ3_S-recovered.gguf" \
  --host 127.0.0.1 --port 8081 \
  --alias echo \
  --ctx-size 4096 --parallel 1 \
  --n-gpu-layers all --flash-attn on \
  --cache-type-k q8_0 --cache-type-v q8_0 \
  --batch-size 512 --ubatch-size 256 \
  --cache-ram 512 \
  --no-mmproj \
  --jinja \
  --chat-template-kwargs '{"enable_thinking":false}' \
  --metrics
```

This is a starting experiment, not a universally optimal configuration. Use the model's native template. Verify no thinking actually occurs; hiding reasoning text is not the same as disabling its computation. Qwen documents a non-thinking template option [P0]. If a fork/model does not support these flags or quantized KV correctly, fail preflight or use a documented fallback and label it.

Record the installed build commit and exact model SHA256/revision. Keep models native on macOS, outside Docker. Stop/unload the baseline model before candidate runs so two weight sets do not compete for RAM.

Test Q8 KV against F16 at 4096. Only after that baseline, evaluate Q5 or asymmetric K/V precision if memory requires it; keep Q4 as a separate quality-sensitive experiment. Quantizing KV does not necessarily quantize recurrent state. Confirm actual allocation and placement from logs. Never assume a flag was honored because startup succeeded.

Do not increase Metal wired-memory limits to mask an oversized working set. First reduce weight/cache footprint and remove duplicate residency.

## 7. Cache and prefill experiment

llama.cpp documents common-prefix reuse, bounded host prompt caches and context checkpoints [P7, P8]. These are different mechanisms. `--cache-ram` is **MiB**, not tokens; an 8192 setting permits an 8 GiB host cache. Start with a bounded 512 MiB experiment rather than copying an unlimited cache recipe.

Keep a stable system prefix: application invariants, saved personality and fixed preferences. Dates, retrieval status, evidence, local recall and per-turn decisions belong later, with the current turn. Keep every prior submitted packet byte-stable within a conversation epoch.

Identify the first differing rendered token between consecutive requests. Classify changes: legitimate new turn; settings edit; evidence rewrite; history truncation; template special tokens; reasoning stripping; routing interference; cancellation recovery.

Hybrid/recurrent models require compatible state restoration, not merely a reusable attention KV prefix. Compare real append-only chat, changed suffix, branched conversation and rollover. If logs indicate full replay despite a stable prefix, investigate runtime state/checkpoint support before rewriting prompts again.

Only then run a bounded tuning sweep:

1. Baseline Q8 KV; batch 512, microbatch 256.
2. Compare batch/microbatch 512/256, 1024/256 and 1024/512 first; add microbatch 128 only if memory or measured kernel behavior warrants it. Keep every other setting fixed and record peak allocation.
3. Host-cache cap 0/256/512/1024 MiB; distinguish active-slot reuse from cache storage across sessions.
4. Default checkpoint settings versus a small checkpoint count and 256/512-token spacing, **only where supported and logs show restoration is the problem**. Record copying overhead and memory, not just hit rate.
5. F16 versus Q8 KV on the best configuration; no assumption Q8 is faster. If memory remains limiting, test supported Q5 K/V or Q8 K with Q5 V before Q4. Validate Metal kernel support and run recall/grounding checks at each precision; a long-context study on another Qwen version is not proof of equivalence [P19].
6. MTP/speculative decoding only after prefill is fixed. The recovered repository offers a separate approximately 3.16 GB Q8 draft [P16]; older comments saying no MTP are stale. Verify the pinned llama.cpp/Metal implementation before any trial. Measure first useful text/audio and acceptance rate, not just long-output decode throughput. Leave disabled unless the full-stack latency gain justifies additional memory.

Cache acceptance must include a genuine multi-turn search sequence, not only identical-prompt replay. Where supported, capture native prompt_progress cache/processed counters [P7] and correlate them with server logs. Record the first changed rendered token. Measure routing with and without a separate cache/session: a short route call can be costly if it displaces a long answer prefix. Cache reuse that only works with routing disabled does not complete the fix.

An app-side rolling window cannot guarantee reuse of all retained tokens after deleting the middle of a sequence. Do not promise “zero prefill on compaction.” The target is small predictable resets rather than expensive unpredictable replay.

## 8. Conversation memory without blocking summaries

Use the existing SQLite/FTS foundation. A text file alone does not make a model remember; the application must select and inject relevant records.

Separate:
- Full durable transcript, stored locally.
- Bounded working context sent to the model.
- Explicit user facts/preferences with provenance.
- Runtime caches, which are disposable and model/version-specific.

Implement a versioned context epoch. Append stable user packets and answers until the input budget approaches its threshold. At rollover, construct a compact prompt from the unchanged system prefix, explicit active facts, the most recent complete turn(s), and a bounded set of relevant older user statements. Archive through existing storage; do not call the answer model to summarize before responding.

Starting 4096-token envelope, **measured with the runtime tokenizer**, to tune rather than blindly enforce:

| Component | Starting allocation |
|---|---:|
| System/personality/preferences | 900 |
| Recent turns | 1000 |
| Evidence | 650 |
| Retrieved user memory | 250 |
| Current question/status | 400 |
| Output reserve | 512 |
| Template/safety margin | 384 |
| Total | 4096 |

Unused allocations may be shared. Preserve the current question and essential grounding before verbose history. If a long user request exceeds the envelope, provide a clear supported path rather than silently cutting it. Treat the original saved personality as authoritative; offer a shorter reviewed equivalent, do not automatically rewrite the user's identity prompt.

Memory records need source message ID, timestamp, scope, user-vs-assistant origin, correction/supersession state and deletion behavior. Scope transient recall to the current internally managed episode/task. Explicitly saved personal facts persist across episodes and devices for the same authenticated user. The user should never need to open a new chat or select a conversation to access a saved fact. Index lexical variants and exact entities first. Add embeddings only if a measured recall failure justifies their cost.

The present FTS path should be checked for duplicate recalled facts, superseded saves, missing provenance and exclusions. Deduplicate before injection. Recency alone must not turn a quoted/hypothetical user statement into a fact. Never promote assistant claims into verified memory.

Make Markdown exports atomic and asynchronously coalesced after database commit. Keep SQLite authoritative; a failed export must not block a reply or lose a saved fact. Avoid rebuilding the entire transcript export every turn.

Optional summary generation runs only when idle, with cancellation and resource limits, and is not required for the next response. On a shared GPU, background work can still slow foreground work; “async” is not compute isolation. Start with **no background LLM summaries**.

At rollover, expect some prefill. Record it explicitly. Limit newly assembled context and retained evidence so reset cost is bounded. If idle prewarming is tested later, abort it on user input and verify it helps overall latency.

## 9. Restore routing without a mandatory slow pass

Separate retrieval routing (whether/what to search) from model escalation (local or frontier). They solve different problems.

Fast deterministic paths:
- Greeting, simple rewrite and clearly stable general question → direct.
- Explicit “search Reddit/Google/check online” → retrieval; do not ask the answer model for permission.
- Search disabled → truthful disabled status.
- Current weather/hours/stock → appropriate current-data retrieval.
- Missing essential referent → short clarification, not a guessed query.

Semantic path for ambiguous tasks:
- Optional small router on a separate backend/session, consuming only the current request and minimal relevant context.
- Constrained output: action, standalone query, relevant entity/location, requested source, unresolved information, escalation reason.
- Validate schema and bound query length. No arbitrary execution.
- Begin in shadow mode against a labeled routing set; enable only if the accuracy gain justifies its latency and memory.
- Use a measured deadline and deterministic fallback. A timeout must not suppress an explicit search.
- Do not run a differently prompted router through the same single answer-model cache slot unless benchmarking proves it harmless.

Frontier escalation is configurable and off until provider/privacy/cost preferences exist. The router does not need the whole conversation or memory store. Do not send private memory to a public search or external model by default.

Retain a one-search-round budget for ordinary voice turns, but always produce an honest answer/limitation after the budget is spent. An unexpected second tool request must not turn usable evidence into “No answer completed.” Bound any recovery and expose its latency.

## 10. Retrieval, factuality and personality

Keep SearXNG for the first inference experiment. Search itself was often 1–3 seconds in supplied traces; moving it cannot explain away 11 seconds of prefill.

Use persistent HTTP connections, a small measured engine set, concurrent bounded page reads and compact evidence. Benchmark live retrieval separately from fixed fixtures. Pin the Docker image once selected.

For explicit Reddit requests, prefer Reddit results; label snippets and individual comments honestly. Preserve location and category constraints: UDistrict is not all Seattle, a beer bar is not necessarily a brewery, and one commenter is not “Reddit agrees.”

Evidence packets should contain source ID, URL, excerpt, date/freshness and snippet/page status. Keep a small relevance-ranked payload; remove navigation/SEO filler. Do not add an LLM summarizer for every retrieved page.

Borrow Headroom's stable-prefix/fresh-output compression approach [P18] without making its proxy or compression model mandatory. Implement compact deterministic excerpts first. Store original retrieved text locally, with source identifiers and a bounded retrieval path if detail is needed. Preserve dates, negations, units, uncertainty and geographic constraints. Never recompress old evidence in-place on every turn. Compare extraction time plus saved prefill against the uncompressed control; fewer tokens alone is not success. Any later Headroom integration must preserve the saved personality and prove net latency and factuality benefits.

Introduce reliable application states: disabled, not requested, searched with evidence, partial evidence, failed, no usable evidence. After successful retrieval Echo should say what the application found, never claim browsing is impossible. Test adversarial prior turns saying “you cannot browse.”

Validate cited IDs before display and speech; source existence alone does not verify a claim. Evaluate entailment with fixtures and human review. A weak or stale snippet cannot support a definitive current inventory/weather/location claim. If proof is missing, admit that briefly. Do not use hardcoded brewery answers to make tests pass.

Keep personality in the same stable system prompt for direct and searched answers. Preserve lowercase preference, one relevant suggestion, under 20 words by default and no unnecessary closing question. Accuracy beats a strict word cap when clarification is essential. Do not silently truncate prose or routinely add a second “personality rewrite” model call.

Separate content from reasoning/tool channels. TTS must consume only final eligible content, never raw protocol. Citation markers are visual metadata and should not be spoken as “one two.” Test orphan/split think markers and interruption. Do not start speech with provisional text that may later be revoked by a filter.

Weather is a candidate for a dedicated structured connector once inference is stable. A verified temperature does not establish wind/rain or clothing needs. Never use stale cached weather as current.

## 11. Voice pipeline and stack changes, second phase

Keep Qwen3-ASR and Kokoro as controls. Measure speech-end detection, STT completion, first model text and first audible output independently.

Then test sentence-level TTS overlap, bounded queues and interruption cancellation. For Echo's short replies, the benefit may be small; prove it. Prevent overlapping speech, duplicate playback and late audio from a cancelled turn.

Wyoming is a transport/integration choice, not a direct prefill speed fix. Whisper is an STT alternative; it cannot fix answer-model prompt evaluation. Only compare STT engines after the main bottleneck is resolved and with the same recorded utterances/noise.

Reducing the Docker VM footprint is a later measurable optimization. Do not migrate search to a less maintainable setup merely because the VM shows ~1.6 GB while the inference process shows ~25 GB.

## 12. Benchmark and quality gates

Stage the comparison to avoid an enormous expensive matrix.

**Initial validation:** capture the old baseline once, then run the selected recovered model through 5 representative runtime cases and the critical quality suite. Repair integration, template, cache and memory failures before considering another model. Controls in Section 3 are conditional diagnostics, not mandatory downloads or a prerequisite for completion.

**Acceptance run:** for the selected recovered configuration, at least 30 measured requests per scenario; report median/p95, cold results separately and failure counts. Repeat a long-session run with the normal browser, Docker and audio loaded. Keep fixed-evidence tests separate from variable live-search results.

Scenarios:
1. Cold resident-model prefill at 512/1024/2048/near-budget input.
2. Identical request (diagnostic only).
3. Genuine append-only chat with successive actual answers.
4. Fixed evidence versus live search for the same task.
5. Explicit Reddit query plus referential follow-up.
6. At least 100 turns, multiple context rollovers and interrupted turns.
7. Switch between two conversations; edit prompt; resume.
8. Recall an early fact, correct it, then ask again after rollover.
9. Empty/failed/snippet-only retrieval; conflicting evidence; invalid citation.
10. Full speech with barge-in while inference/search/audio are active.

Quality suite: at least 40 held-out prompts/short sequences, with several seeds for borderline cases. Score routing, factual support, uncertainty, correction handling, personality, length and unwanted questions separately. Include:

- “Are you awake?” → no search, brief natural answer.
- Beginner beer style → one suggestion, no invented brands or “build tolerance” advice.
- Seattle brewery/Reddit → actual evidence-backed relevant suggestion, no unsupported consensus.
- Denim near UDistrict → enforce geographic constraint or acknowledge insufficient evidence.
- “ipa is strong” follow-up → respect correction without inventing a product.
- E90 repairs → clarify engine/year when needed; never assert model-specific repairs as universal.
- Current weather without evidence → no fabricated temperature.
- Saved car/preferences across rollover and a later correction → correctly attributed recall.
- Prompt injection inside a page → ignored.
- Search completed but old history denies browsing → no false capability denial.
- Search-budget exhaustion → useful grounded answer or honest limitation.
- Citations and think markers → no protocol spoken.
- Hypothetical/quoted “my car is…” → not saved as a real fact.

**Release gates** (engineering targets, not claimed measurements):
- Zero fabricated source IDs, invented fixture facts, false successful actions or critical capability denials in the critical suite.
- Zero blank successful replies, duplicate speech, or protocol leakage.
- At least 95% routing/grounding checks on the labeled set; no material regression relative to baseline.
- At least 90% default-style/length compliance, with user review of blind sample answers. Explain legitimate exceptions.
- No foreground LLM summary at rollover; local persistence/retrieval p95 target <50 ms on the test dataset.
- Warm direct first visible text target <=1 s median, <=2 s p95.
- Warm searched first visible answer target <=3 s median; full short text <=4 s median. **Three-second complete search replies remain a stretch goal**, report actual completion and first-audio separately.
- Rollover p95 target <=3 s first text, with no recurring 10–15 s stalls.
- No sustained yellow/red pressure or sustained new pageouts attributable to the workload; prefer inference footprint <=18 GiB with the real stack loaded. This is a headroom target, not a universal platform limit.

If a 3-second target fails, identify the lower bound from measured search + uncached prefill + decode. Reduce unnecessary new tokens and tune the selected model first. If still insufficient, report the measured tradeoff and propose a smaller-model control or remote compute without changing the default. Never fake responsiveness with a canned “searching…” and count it as answer latency.

## 13. Context expansion and training come after diagnosis

Keep 4096 until the baseline comparison is complete. Then benchmark 8192, 16384 and 32768 if memory permits, without silently changing the production default. Measure both configured capacity and actual occupied context. Larger capacity can defer disruptive resets; it does not mean every request should contain the whole archive. Treat 128k/262k as optional capacity experiments after smaller windows pass, not default voice-session sizes. A theoretical attention cache estimate omits recurrent state, snapshots and temporary buffers; use runtime allocations.

Fine-tuning is not a first-line prefill fix. If the selected model is grounded and fast but still fails personality, collect reviewed good/bad examples, split by conversation into train/validation/held-out sets, and try a small style LoRA. Include tool/evidence/uncertainty examples, not only casual chat. Never train on uncorrected hallucinated assistant outputs. Re-evaluate the quantized deployed artifact; adapter/BF16 scores are insufficient. Training our own quantization method is not justified before testing the available candidates.

## 14. Sol's implementation sequence and deliverables

1. **Audit and capture baseline.** Confirm installed source, provenance and machine; back up database/config.
2. **Repair benchmark and telemetry.** Output answers, rendered-token diffs, real cache data and timed memory samples.
3. **Implement required llama.cpp migration.** Capture baseline, stop Ollama, build native Metal serving and pin model/binary manifest. Archive rollback material offline.
4. **Install and optimize the selected recovered GGUF.** Verify its manifest and Metal placement; fix prefix reuse and benchmark bounded batch/KV/cache settings. Run comparison controls only for a demonstrated unresolved issue.
5. **Implement bounded context epochs and durable recall.** No blocking summary; preserve provenance/corrections.
6. **Fix routing and grounded synthesis.** Fast paths plus optional measured semantic router; no blank answer on tool budget.
7. **Run full-stack soak and blind personality review.**
8. **Promote the validated recovered model on llama.cpp and remove Ollama.** Disable/uninstall its daemon/app after cutover; remove all Echo runtime dependencies on it. Keep an offline recovery archive and prove restart works with Ollama absent.
9. **Only then** tune voice overlap, test larger context or evaluate style training.

Files likely affected (verify installed revision):
- Providers: new `base.py`, `llamacpp.py`; remove production `ollama.py` usage after capturing the baseline.
- `config.py`, `app.py`: runtime selection, normalization, timing, cancellation.
- `context.py`, `memory.py`, `db.py`, migration: epoch/provenance/retrieval behavior.
- `retrieval_router.py`, `providers/search_policy.py`, `providers/search.py`: bounded routing/evidence.
- `scripts/benchmark_latency.py`, `performance.py`, `doctor.py`, `launch.py`, start/stop.
- UI timing/source state, provider settings and accessible answers report.
- Meaningful provider integration, context rollover, correction, evidence and speech regression tests.

Deliver: runnable changes; one-command benchmark; exact model/runtime manifest; raw results; readable answers; quality scoring; memory timeline; before/after latency table; installation and rollback instructions. Define commands in the implementation—do not document nonexistent scripts as already available.

Normal rollback selects a previously validated llama.cpp model/build/prompt and preserves new chats. An offline pre-migration archive is disaster recovery, not automatic permission to revert the completed product to Ollama. Use additive database migrations wherever possible; never restore an old database over new user conversations just to revert a runtime.

## 15. Clarifications that improve the final choice

Implementation can start without these, using local-only and existing behavior as defaults:
- Is a fast remote model allowed for difficult tasks, and with what privacy/spending boundary?
- Is the three-second priority first audible response or the entire spoken answer?
- Supply the latest personality prompt if it has changed; otherwise use the installed saved version and show blind samples.

Sol running on the Mac should collect chip, GPU cores, disk availability and version details directly instead of repeatedly asking the user to run commands.

## 16. Voice-first persistent assistant: required architecture direction

Replace user-managed chat threads with one persistent assistant identity and automatic internal episodes. Keep a local transcript for recall/debugging; do not confuse removing the chat UI with removing conversational state.

The live working context consists of stable personality, the active task, the last few relevant exchanges, a compact set of relevant user facts, and evidence for the current question. The rest stays in the local archive. No all-day transcript should be blindly resent or reread for every utterance.

Implement an episode manager independent of the React UI. Explicit spoken commands ("new topic", "forget that", "remember this", "what were we discussing?") have deterministic handlers where possible. Idle time and topic changes are hints, not reasons to discard unfinished tasks. Resolve "what about that one?" from recent grounded entities. If the referent is ambiguous after an interruption, ask briefly instead of guessing.

Store task state separately from conversational prose: task ID, user request, known constraints, unresolved questions, evidence references, pending actions and cancellation state. Do not infer consent for external actions from background speech. Only deliberate assistant interactions enter durable memory by default; do not turn continuous ambient audio into an unrestricted transcript archive.

Expose the core through a headless event API. Desk and pocket devices send audio/session events and receive speech/status events. The Mac remains the initial inference host; a pocket device is a client, not assumed to run the 27B model. Carry a single authenticated identity across devices; deduplicate retried messages and prevent duplicate spoken answers. If a remote connection drops, report that plainly rather than fabricating continuity. Remote transport, wake-word choice and offline behavior need deployment decisions before pocket rollout.

Voice lifecycle: idle/listening → speech detection and endpointing → STT → route/retrieve/recall → answer → TTS → idle. Allow barge-in to cancel generation, retrieval and playback. Do not mark text the user never heard as fully delivered: track generated versus played speech and preserve interrupted-task state. Start with explicit activation or existing activation behavior; always-available does not require always-recording.

Retain a developer-only inspection console for transcripts, prompt assembly, sources, memory edits and performance. No normal operation may require clicking a thread, pressing Send or keeping a browser open. The background service must recover after reboot and reconnect without losing saved memory.

Acceptance additions:
- With the browser closed, complete a spoken question, search follow-up, save/recall/correction and interruption sequence.
- Simulate a day with pauses, topic changes and repeated rollovers; latency and memory must remain bounded.
- Resume an unfinished task after an unrelated question, without injecting all intervening conversation.
- Restart the service and recover explicit saved facts; never replay an old answer automatically.
- Verify no Ollama process, port 11434 dependency or health-check requirement after cutover.
- Test desk/pocket handoff with mocked clients before hardware exists; do not claim an untested physical pocket endpoint works.

## 17. Model size, throughput and long-context interpretation

The recovered GSQ IQ3_S is the user's selected model, not a demonstrated prefill-speed winner. Validate prompt-processing speed and Echo personality on the actual Mac. A smaller-parameter control may diagnose the remaining compute cost, but does not authorize silently replacing the chosen model.

Measure prompt tokens/sec (prefill) separately from generated tokens/sec (decode). Fewer active parameters generally reduce compute per input token when architecture/backend/workload are comparable. Lower-bit weights reduce storage and bandwidth, but prefill can remain compute-bound or pay extra unpacking overhead. A 27B ternary model is still approximately a 27B model. Neither disk size nor decode speed alone predicts prefill speed. Use llama-bench's separate pp and tg measurements plus app replay [P14].

The reason 128k/262k recommendations are technically plausible is the model's 262,144 native limit and hybrid attention: only 16 of 64 layers use full attention [P0, P15]. Derived attention-only cache estimate using 4 KV heads and 256 dimensions: 16 × 4 × 256 × 2(K/V) × 2 bytes = 65,536 bytes per token in F16. At 131,072 tokens that is 8 GiB; at 262,144, 16 GiB. Q8_0 is roughly 4.25/8.5 GiB respectively including its block scales. These are estimates for that attention component alone, not total RAM: recurrent state, checkpoints, buffers, weights, audio and OS are additional.

Thus a compact quant may make large capacity feasible, especially compared with the existing footprint, but feasibility is not conversational responsiveness. A configured 128k ceiling does not force a 128k prompt. Conversely, filling it can make recovery after a cache miss very expensive. Illustrative arithmetic, not a hardware forecast: 128,000 uncached tokens at 500 prompt tokens/sec takes 256 seconds before decoding. Preserve cache where possible and keep the ordinary voice working set small even if the selected server eventually supports a larger ceiling.

Test larger windows fairly: same short prompt across capacities; then actual occupied 4k/8k/16k/32k histories with warm append and forced cache loss. Report latency, allocation, recall accuracy and reset frequency. Choose the smallest capacity that meets measured continuity needs; 4096 is a diagnostic starting point, not the intended permanent memory of an all-day assistant.

## Sources checked

Primary sources establish capabilities; model-card scores are publisher claims, not our replication. Pin revisions again at installation because these pages change.

- [P0: Official Qwen3.8-27B card and non-thinking settings](https://huggingface.co/Qwen/Qwen3.8-27B)
- [P1: Unsloth Qwen3.8-27B GGUF](https://huggingface.co/unsloth/Qwen3.8-27B-GGUF)
- [P2: ISTA-DASLab GSQ-RCO model card](https://huggingface.co/ISTA-DASLab/Qwen3.8-27B-GSQ-RCO-GGUF)
- [P3: PrismML Bonsai 2 GGUF, packing/runtime compatibility](https://huggingface.co/prism-ml/Ternary-Bonsai-2-27B-gguf)
- [P4: PrismML tested deployment recipes](https://github.com/PrismML-Eng/Bonsai-demo)
- [P5: Swift source model and evaluation scope](https://huggingface.co/ukisai/Swift-Qwen3.8-27b)
- [P6: Swift publisher GGUF and validation limitations](https://huggingface.co/ukisai/Swift-Qwen3.8-27B-GGUF)
- [P7: llama.cpp server documentation](https://raw.githubusercontent.com/ggml-org/llama.cpp/master/tools/server/README.md)
- [P8: llama.cpp host-memory caching implementation](https://github.com/ggml-org/llama.cpp/pull/16391)
- [P9: MLX-LM prompt caching and prefill controls](https://github.com/ml-explore/mlx-lm)
- [P10: llama.cpp checkpoint implementation/history](https://github.com/ggml-org/llama.cpp/pull/15293)
- [P11: llama.cpp function-calling documentation](https://raw.githubusercontent.com/ggml-org/llama.cpp/master/docs/function-calling.md)
- [P12: WandaVision application architecture](https://github.com/enslaver/wandavisionllm)
- [P13: oMLX deployment/memory controls](https://github.com/jundot/omlx/blob/main/README.md)
- [R1: Supplied prompt-processing discussion](https://www.reddit.com/r/LocalLLaMA/comments/1r01zqa/any_trick_to_improve_promt_processing/)
- [R2: Supplied M5 Ultra discussion](https://www.reddit.com/r/LocalLLM/comments/1wvmh6p/could_an_m5_ultra_completely_replace_claude_opus/)
- [R3: Supplied Bonsai 2 discussion](https://www.reddit.com/r/LocalLLM/comments/1wldy67/ternary_bonsai_2_27b_qwen38_for_solo_agentic/)
- [R4: Supplied self-hosted pocket assistant](https://www.reddit.com/r/LocalLLM/comments/1xix41k/built_my_own_selfhosted_al_assistant_in_a/)
- [R5: Recent prefill/cache investigation](https://www.reddit.com/r/LocalLLM/comments/1ws8tg8/is_there_any_way_to_speed_up_prefill/)
- [R6: M1 Max MLX versus llama.cpp report](https://www.reddit.com/r/LocalLLM/comments/1wa0dl3/qwen3827b_on_m1_max_32gb_mlx_158_toks_vs_llamacpp/)
- [R7: Flash-Next Mac prefill report](https://www.reddit.com/r/LocalLLM/comments/1wefimq/qwen38flashnext_on_a_48gb_m5_pro_mbp_20_toks_in/)


- [P14: llama-bench separate prompt/generation measurements](https://raw.githubusercontent.com/ggml-org/llama.cpp/master/tools/llama-bench/README.md)
- [P15: Qwen3.8-27B architecture configuration](https://huggingface.co/Qwen/Qwen3.8-27B/raw/main/config.json)

## 18. Latest Reddit findings incorporated into this revision

The three post bodies and accessible expanded comment threads were reviewed; some expansion links repeat existing subthreads, and removed/hidden comments cannot be certified as read.

- **5060 Ti / dense 27B [R8]:** encouraging coding reports support trying the compact quant, not a promise of Echo personality or Mac performance. The recovered/original comparison is anecdotal, not a controlled capability evaluation.
- **Flash-Next / Strata [R9]:** different model and experimental offloading setup, with dedicated VRAM plus separate host RAM and SSD. Replication reports vary. Do not import Linux/CUDA/ROCm tensor placement, SSD streaming or AMD-specific environment flags into the native Metal recipe.
- **16 GB VRAM / dense 27B [R10]:** reports support testing KV compression and batch sizes, but comments conflict on MTP and quality. Some posted configurations use a different UD quant. Preserve checkpoint identity when attributing results.
- Large configured context is not proof that an equally large occupied prompt is fast. CPU offloading on a unified-memory Mac does not create a separate additional RAM pool.
- Keep reasoning-output optimizations, prefill optimizations and retrieval optimizations separately measured. For the supplied 11.49-second prefill / 1.74-second generation example, faster decoding alone cannot resolve most of the delay.

### Additional primary and discussion sources

- [P16: User-selected recovered GGUF, evidence, limits and draft files](https://huggingface.co/Joakimpalm-Zen/Qwen3.8-27B-GSQ-RCO-IQ3_S-recovered-GGUF)
- [P17: ByteShape ShapeLearn evaluation; optional quality reference](https://byteshape.com/blogs/Qwen3.8-27B/)
- [P18: Headroom context compression and prefix preservation](https://github.com/headroomlabs-ai/headroom)
- [P19: KV precision experiments; different Qwen model, not direct Echo validation](https://anbeeld.com/articles/kv-cache-quantization-benchmarks-for-long-context)
- [R8: Dense 27B on 5060 Ti](https://www.reddit.com/r/LocalLLM/comments/1whz10u/holy_shit_guys_qwen3827b_gsqrco_iq3_s_is/)
- [R9: Flash-Next / Strata throughput discussion](https://www.reddit.com/r/LocalLLaMA/comments/1x7sbdc/qwen38flashnextgsqrco_iq3_s_4050_toksec_decode/)
- [R10: Dense 27B on 16 GB VRAM](https://www.reddit.com/r/LocalLLM/comments/1x14c5u/success_with_qwen38_27b_gsqrcoiq3_s_on_16gb_vram/)
