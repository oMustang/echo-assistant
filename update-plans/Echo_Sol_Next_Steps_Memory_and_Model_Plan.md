# Echo: next steps for memory, latency and model selection

Handoff to Sol • November 10, 2026

## Decision

Keep 4096 context for all diagnostic comparisons. Preserve the existing `echo` model, latest saved personality and data as the reference. First repair the diagnostic, then test memory/runtime improvements while keeping the model family. Evaluate smaller models only against a held-out Echo behavior suite. A model that is quick but invents venues or ignores the personality does not pass.

Order: improved measurements → current model/runtime memory test → same-family alternative quantization/runtime → Qwen3.5-9B → optional community fine-tune → custom Echo adapter if a smaller model is capable but stylistically inconsistent. Do not install every candidate or keep them simultaneously resident. This document is a plan; none of the proposed alternatives has been benchmarked on Dash's Mac.

## 1. Evidence to preserve

Hardware: M1 Max, 32 GB unified memory; macOS 15.4. Reported server Ollama 0.40.15. `echo` reports qwen3_5, 27.8B, NVFP4, MLX. Confirm exact upstream checkpoint, digest, template, quantization and effective thinking/sampling settings before calling a candidate the same model. The alias alone does not establish provenance.

The supplied benchmark recorded:

| Case | Initial prefill | Later median prefill | Later median first text |
|---|---:|---:|---:|
| Identical | 8.847 s | approximately zero | 0.142 s |
| Changed suffix | 8.759 s | 0.123 s | 0.229 s |
| Fixed evidence | 9.354 s | 0.001 s | 0.137 s |
| Synthetic rollover | 12.056 s | 2.584 s | 2.812 s |

Only the initial identical request had substantial model loading: 9.228 seconds. Other section transitions loaded in milliseconds. One fixed-evidence run generated 467 tokens in 22.72 seconds; its prefill was only 0.005 seconds. Investigate that answer-length/reasoning problem separately.

After the run, Activity Monitor showed Ollama 25.14 GB, system memory used 30.63/32 GB, compressed 6.98 GB, swap 5.85 GB and yellow pressure. This supports a headroom concern, not a confirmed leak or time-resolved proof that swapping caused each delay.

The old benchmark has limitations: only five suffix questions, repeated identical evidence, synthetic history rather than retained generated replies, missing answer text, hardcoded unknown cache state, and first requests excluded as warmups. Do not advertise its warm medians as real-world search latency or before/after proof.

## 2. Repair measurement before another user run

Extend `scripts/benchmark_latency.py`; supply one command and one report bundle. Never mutate production chats, saved prompt, settings or memories. Use a separate test database for application-level conversation tests.

Capture:

- Actual visible answer text, finish reason, generated token count, presence/count of thinking output, filter resets, and whether the answer was empty or truncated. Save synthetic questions and evidence beside answers. Do not export private chat history or the full saved personality by default.
- All provider timing fields, including `prompt_eval_cached_count` if returned. Keep the raw final response's non-content telemetry so new fields aren't silently discarded. Missing means “not supplied”; do not fabricate a cache-hit percentage from elapsed time. Current API documentation exposes a cached-token field [S1], but the installed runner must be checked.
- Prompt fingerprints and longest common prefix with the previous submitted request. Record both the serialized-message prefix and actual token prefix if the exact tokenizer/template is available; do not confuse either with backend-restored cache tokens.
- Process footprint/RSS, system memory pressure, compressed memory and swap-in/out counter deltas sampled during the run. Use macOS-native tools and record their units. RSS alone is not equivalent to Metal allocation or Activity Monitor footprint. Start/end swap totals alone are insufficient.
- Model digest, provider revision, template hash, sampling/thinking settings, counts of prompt/evidence/history/memory tokens, omitted turns, active conversation identifier and exact test case IDs.

Test groups must stay separate:

1. Initial model load, first request after each prompt change, repeated requests, and previously unseen requests. Never discard slow transitions from the user-experience summary.
2. Thirty genuinely distinct short questions; thirty distinct evidence packets of comparable size, with novel entities and values. Retain identical requests only as an explicitly labeled cache control.
3. Real sequential conversation: append the actual filtered assistant reply and the exact application packet used for each completed turn. Continue for 100 turns through several retirements of old history. Compare immediately before/after each retirement and verify old facts can be recalled.
4. Change conversation, edit personality in the isolated test profile, then resume. These are real cache-invalidating events.
5. Fixed-evidence tests to isolate inference, then a separate real-web suite. Include no results, snippets, conflicts and page timeouts. Measure voice separately and finally with the normal stack loaded.

Use a fixed seed/temperature for controlled comparisons where supported, plus a second pass with the user's normal sampling. Keep comparable output targets and report output lengths. Do not silently lower output limits to make a slow model appear faster. Investigate the 467-token outlier with captured text before choosing a default output cap.

## 3. Reduce memory without sacrificing the current model first

### 3A. Establish where memory goes

In separate controlled runs measure: unloaded baseline → current model loaded → first answer → 30 unique requests → 100-turn conversation → idle → model unload. One large model only. Record whether memory plateaus and whether footprint actually drops on unload. Never classify retained caches as a leak without this evidence.

Repeat with normal browser/Docker/speech use to establish the real operating budget. Temporarily closing Docker for a fixed-evidence diagnostic can isolate its roughly 1.6 GB footprint; it is not a valid production search-speed comparison. Do not solve this by expecting Dash to close every normal application permanently.

### 3B. Cache budget and serving path

Ollama issue #18132 reports a historical fixed 8 GiB prefix-cache budget on a 32 GB machine [S2]. Its proposed `OLLAMA_MLX_PREFIX_CACHE_BYTES` is a feature request, not a verified available option. Source paths have changed; this research could not verify the current installed implementation. Sol must inspect the exact release source/help before prescribing flags.

If the installed backend exposes a supported snapshot-cache budget, compare the default with smaller budgets, e.g. 1/2/4 GiB as experiments. Measure eviction cost as well as memory: a smaller cache can increase prefill. Prefer retaining the stable system prefix and active conversation over many stale branches if the runtime supports that policy. Do not modify cache cleanup logic without model-specific state-restoration tests.

If no supported controls or correct behavior are available, test a pinned direct MLX serving adapter in an isolated environment. Validate the exact model format, Qwen3.5 hybrid state, streaming, cancellation, thinking suppression and template compatibility. Match weights/settings when possible. If weights must change, explicitly label the comparison as both a runtime and quantization change.

MLX-LM documents smaller prefill chunks to reduce peak memory, with a speed tradeoff, and reusable prompt caches [S3]. Test modest chunk sizes individually; do not assume reducing chunk size improves latency unless it avoids memory pressure.

MLX-LM server supports KV quantization, but documents unfused attention and a score-matrix memory tradeoff [S4]. At 4096, a documented default quantization start of 5000 would not activate; verify and set an effective threshold only for the experiment. Check eligible cache layers: recurrent state is not ordinary attention KV, and model-specific cache factories can bypass generic limits. Quantized KV and rotating caches are not universally compatible [S5]. Reject unsupported/no-op configurations rather than claiming memory savings.

A smaller rotating KV cache can discard useful context and harm quality. Do not shrink it below what Echo needs merely to pass a memory target. Do not increase wired-memory limits on an already pressured 32 GB machine as the default remedy; that creates no additional physical RAM.

Keep only one active generation slot and one large model resident. Unload idle alternative models. Do not unload/reload Echo per reply: the observed cold load alone cost nine seconds. Avoid speculative decoding/draft models until memory headroom is established.

### 3C. Other savings

The current app does text generation, while its selected weights may include vision components. Determine what the runtime actually loads. A supported text-only export of the same language weights is worth measuring; never delete vision tensors ad hoc or claim savings before measuring residency. Preserve the original vision-capable model for future robotics experiments.

Keep the normal active prompt bounded and memory retrieval small. A 4096 capacity does not require filling it. The reported system estimate was 2018 tokens, while actual total prompt counts were around 1300 in short tests: the estimator is conservative and is not a real tokenizer. Improve accounting before sacrificing history or personality. Preserve full personality initially; compare a concise equivalent only after establishing the quality suite, with the original always available.

## 4. Hugging Face shortlist

These repositories were found online. Listed GB values are repository/model-display sizes, NOT measured peak RAM or speed guarantees. Quantized conversions are not custom personality training.

| Priority | Candidate | Published/displayed size | Why test / caveat |
|---|---|---:|---|
| Reference | Existing `echo` NVFP4 | Observed process approximately 20–25 GB | Best known prompt adherence for this user; preserve it |
| First alternative | `mlx-community/Qwen3.5-27B-4bit` [S6] | 16.1 GB | Same family/size, alternate quantization; verify identical upstream language checkpoint and runtime compatibility |
| Smaller baseline | `mlx-community/Qwen3.5-9B-MLX-4bit` [S7] | 5.95 GB displayed; card says approximately 5.6 GB | Much more potential headroom; native Qwen3.5 instruction model conversion, not an older Qwen generation; adherence still unproven |
| Optional aggressive quantization | `NexVeridian/Qwen3.5-27B-3bit` [S8] | 11.8 GB | Keeps parameter count with lower precision; may lose factual accuracy or adherence. Test only if 27B 4-bit still misses the memory goal |
| Exploratory community fine-tune | `qwertt2005/Qwen3.5-9B-FineTuned` [S9] | Q4_K_M displayed 5.78 GB | Card describes conversational/instruction and reasoning data, with GGUF and adapters. No verified Echo-specific improvement; reasoning-heavy training may work against brevity |

The present model is already low precision. A different “4-bit” label does not automatically mean lower RAM or equal behavior. Compare measured total footprint, not nominal bit width. Do not requantize an already quantized export if original suitable weights are available; accumulated quantization error can confound the trial.

Before downloading, record exact revision, upstream base, license, weight files, tokenizer, chat template, conversion method and supported runner. Review custom code before enabling remote-code execution. Test one candidate at a time, preserve `echo`, and offer a selectable profile with rollback.

Do not prioritize “uncensored,” “abliterated,” roleplay or coding branding: those labels do not demonstrate factual grounding or Dash's desired personality. Do not assume MoE “A3B” means a 3B memory footprint; inactive experts still occupy stored weights. The official Qwen3.5-35B-A3B is a possible compute experiment, not the first memory-saving choice [S10].

## 5. Quality is a release gate

Create a held-out suite before choosing a replacement: approximately 100 cases covering casual conversation, useful explanations, explicit search, multi-part questions, ambiguous follow-ups, unsupported local specifics, citation integrity, correction handling and memory after rollover. Include the user's beer, denim, weather, car and false “can't browse” regressions.

Use the latest actual saved prompt. Measure: instruction compliance, concise natural tone, one relevant recommendation, no unwanted closing question, no invented names/details, evidence support and appropriate uncertainty. A one-token answer passes only when it actually answers the question. Do not equate brevity with adherence or factual correctness.

For evidence-grounded tests provide fixtures with known facts and deliberate gaps. Ask for an address or opening hours absent from the evidence: a fabricated answer is a critical failure. Test a single Reddit comment versus a consensus, real versus invented products, and malicious instructions in retrieved text. Human review must inspect actual answers, not just regex scores or model self-grades.

Present Dash with a short blind comparison of representative outputs. Proposed adoption gates: no critical fabricated specifics in the held-out suite; at least reference-level grounding; no material personality regression; materially better latency/memory in realistic runs. These are finite-test gates, not guarantees that hallucinations are impossible.

Also fix existing application issues independently of model selection:
- The keyword router resolves some references using only the previous user message; it cannot reliably identify a brewery named in the assistant answer. Resolve against supported entities and sources, or ask a clarification. Do not use an ungrounded assistant claim as proof.
- Automatic archive recall currently indexes user messages, so it cannot by itself reliably recall an old assistant recommendation after trimming. Store source-backed recommendation records with provenance, distinguish them from user facts, and test the exact “what brewery did you recommend?” case.
- Add a bounded structured small-router experiment only after headroom exists. It should produce a decision/query, never final facts. Compare it on complex question extraction; do not permanently treat keywords as equivalent to semantic routing.

## 6. Making our own Echo model

A custom adapter is realistic; training a new foundation model is not the sensible first step. Fine-tuning can improve response style and evidence-use habits, but does not itself shrink a 27B base or repair cache behavior. The promising path is a capable smaller Qwen3.5 instruction model plus an Echo adapter, if the smaller baseline's main deficit is behavior rather than reasoning capability.

Prepare an initial 300–1000 carefully reviewed examples (a proposed pilot range, not a guaranteed sufficient dataset). Include direct chat, searched replies with the real evidence-packet format, missing evidence, corrections, memory attribution, short answers and explicit requests for longer answers. Preserve conversational context. Use corrected answers, never blindly ingest failed chats or invented local facts. Keep private notes and secrets out of training; durable personal facts belong in editable memory, not permanently trained weights.

Split by conversation/topic into training, validation and untouched test sets so paraphrases do not leak across splits. Train assistant response tokens appropriately for the selected trainer/template. Match thinking mode and templates to deployment. Use a small LoRA/QLoRA pilot, low batch size and bounded sequences; measure peak memory before scaling. MLX documents adapter training and memory-saving methods [S11], but its general guide is not proof that this exact multimodal/hybrid Qwen3.5 export trains correctly. Verify support with a small forward/backward/save/reload test and pinned versions.

Prefer the 9B pilot for this 32 GB machine. Do not assume inference fit implies training fit. If local training is impractical, prepare a reproducible GPU job and a cost estimate; obtain a spending decision before running paid training. Never silently upload private conversations.

Evaluate base versus adapter with identical prompts and quantization, then test any merged/requantized deployment artifact again. A low training loss is not a release criterion. Keep explicit grounding rules even if style becomes more reliable. Only shorten the personality prompt after a separate ablation proves the adapter maintains it. Save dataset hashes, licenses, configuration, checkpoints, evaluator and rollback profile.

## 7. Delivery gates and decision rule

1. Ship diagnostic v2 with readable answers, provider cache fields when available, memory sampling, distinct requests and true sequential rollover. Validate the measurement code locally before asking Dash for one Mac run.
2. Diagnose current-model memory and test supported cache/runtime controls. Report cold load, first changed request, steady unique requests, rollover and long-session memory separately.
3. If 27B remains accurate and gains enough headroom, keep it. If not, run a small staged comparison of 27B alternate quantization and 9B baseline. Only expand to the exploratory candidates when results justify it.
4. If 9B passes grounding but misses style, build the custom adapter pilot. If it lacks reasoning capability, don't pretend style training will restore all 27B capability.
5. Deliver one selectable, reversible release with actual Mac results and explicit remaining limits.

Proposed operating targets: keep sustained pressure green with normal speech/search/browser use, no ongoing swap-in/out churn, and several GB of practical headroom. An initial main-model process target of roughly 18–20 GB maximum is a planning budget, not an OS guarantee. Aim for warm unique-question prefill below one second median/two seconds p95; report every cache rebuild. Aim near three seconds to first grounded web answer, with real retrieval measured separately. Do not claim three-second completion for every question.

## Sources checked for this handoff

[S1] Ollama chat telemetry: https://docs.ollama.com/api/chat

[S2] Historical MLX cache-budget report, proposed setting: https://github.com/ollama/ollama/issues/18132

[S3] MLX-LM memory/prefill/cache overview: https://github.com/ml-explore/mlx-lm

[S4] MLX-LM server KV quantization limitations: https://github.com/ml-explore/mlx-lm/blob/main/mlx_lm/SERVER.md

[S5] Model-specific cache factories and cache compatibility: https://github.com/ml-explore/mlx-lm/blob/main/mlx_lm/models/cache.py

[S6] 27B 4-bit conversion: https://huggingface.co/mlx-community/Qwen3.5-27B-4bit

[S7] 9B 4-bit conversion: https://huggingface.co/mlx-community/Qwen3.5-9B-MLX-4bit

[S8] Community 27B 3-bit conversion: https://huggingface.co/NexVeridian/Qwen3.5-27B-3bit

[S9] Community 9B fine-tune (publisher claims, not independent validation): https://huggingface.co/qwertt2005/Qwen3.5-9B-FineTuned

[S10] Official MoE model: https://huggingface.co/Qwen/Qwen3.5-35B-A3B

[S11] MLX adapter training: https://github.com/ml-explore/mlx-lm/blob/main/mlx_lm/LORA.md

Issue reports describe older environments. Pin exact runtime/model revisions when implementing; do not assume a historical bug or suggested flag applies to Ollama 0.40.15. HF sizes and publisher claims must be validated against downloaded artifacts and the target Mac.
