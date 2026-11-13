# Sol handoff: retrieval correctness, useful memory, speed and desktop delivery

November 11, 2026. Planning only. No application/configuration changes or push authorized by this planning turn. Preserve accepted deeper page reading, conversational style, optional short default search acknowledgment and strong under-20-word preference without truncation.

## Verified baseline and objectives

The Firefly turn took 11.84 s: first model request 2.95 s, retrieval 1.47 s, grounded generation 7.34 s (4.02 s new-input processing plus 3.31 s decoding). Only about 0.07 s is outside these stages. The archived source repeats the same announcement four times; reconstructing the existing passage selection preserves all four. Cached tokens were 1497; 487 tokens still needed evaluation. This is avoidable duplicate evidence and sequential work, not evidence of an unexplained stall.

Local retrieval correctness is independently broken. The transcript records an unsourced claim that Blue Owl Workshop is a jewelry maker, corrected after an explicit search. A bagel request for U District led to “What's U District?” and a later unverified neighborhood assertion. Do not assume every error is poor search-engine recall: distinguish missing lookup, wrong query/location, inadequate sources, lost prior evidence and synthesis hallucination. “Vintage” and “selvedge” are different constraints; finding a denim store does not prove vintage inventory.

The selected GGUF metadata declares `qwen35.context_length = 262144`, `n_ctx_train = 262144`, and `n_ctx_orig_yarn = 262144`. Native startup explicitly reports active n_ctx_seq=4096 below training capacity. The filename's Qwen3.8 branding and internal qwen35 architecture label are different metadata; neither should be used to invent a different model identity. Report declared context as **262,144 tokens / 256k**, not a measured long-context quality guarantee. Active allocation is **4,096**, 1/64 of that capacity. Output reservation and system/tool instructions further reduce available conversation space. App history policy and an approximately 7000-token input cap are separate bottlenecks; profiles/provider validation currently stop at 65536.

The reported 25 GB memory use needs attribution: macOS total used memory, Python RSS, Metal allocation, page cache, compressed memory and swap are not interchangeable. The Mac has 32 GB unified memory. Do not set a target of consuming 30 GB merely to fill RAM. Current profile: 4096 context, batch512/ubatch256, Q8 KV, 512 MiB host prompt cache, one slot, all model GPU layers, flash attention.

## Stage 1 — remove duplicate work without sacrificing evidence

Deduplicate exact normalized paragraphs and repeated sentences before budgeting. Handle social-page title/body duplicates and near-identical variants conservatively. Preserve provenance and the complete extracted original separately. Never merge contradictory numbers, dates or qualifications. Retain one coherent statement with its subject/heading, and retain genuinely different supporting details. Do not replace full-page evidence with snippets or add a model summarizer.

Measure the final serialized tool packet with the actual tokenizer, including JSON/template overhead. Report downloaded/extracted/selected/rendered sizes separately. Test repeated announcements, tables with repeated labels but distinct rows, quoted updates, conflicting versions and multiple sources. Reproduce the four-copy case, then test unrelated unseen sources. Gate on both reduced evaluated tokens and retained answer-bearing facts.

At the observed rate, 100 avoided input tokens corresponds to roughly 0.83 s of prefill in this run; this is a conditional estimate, not a promised speedup. A shorter stored full page has no benefit unless the actual rendered model input shrinks.

## Stage 2 — make search intent and grounding reliable

Add a narrow zero-generation search path for unambiguous, standalone explicit lookup requests or a UI-supplied search query. The remainder of a request such as “Do a search to see the new ASTS and Firefly partnership” is already a usable query. Dispatch retrieval and acknowledgment directly, then make one grounded answer generation. Preserve a stable conversation/template representation so bypassing the first generation does not erase the latency saving through a cache miss.

This path must not submit private narrative wholesale or treat any mention of “search” as a command. Handle quoting, negation, rewriting and discussion of retrieval. A pronoun-only request, missing location, conflicting constraints or sensitive supplied details should use semantic resolution/clarification rather than reckless text forwarding. Record which path was chosen and why. Keep the native one-pass speech/tool path for all other turns; no unconditional classifier call or keyword list of venue names.

For indirect local recommendations and factual follow-ups about a specific establishment, require verification before specifics are asserted. Strengthen the native tool policy with general category-level instructions, not patches for Blue Owl or bagels. Evaluate unseen paraphrases, references, corrections, shopping constraints and geography. If the model still ignores tools, treat it as a failed policy gate and compare a constrained action-or-answer protocol in the same generation; do not add an unmeasured second inference pass to every turn.

Resolve location from explicit current text or clearly established recent dialogue. U District can mean University District in the established Seattle context; do not assume Seattle in unrelated conversations. Preserve user corrections such as intended district or product type. Named places must retain their identities; similarly named stores are not substitutes. Never invent an address, neighborhood or inventory to fill a gap.

Retain a compact, source-linked record of recent research and the native tool exchange while its conversation turn remains active. Follow-ups like “What about that shop?” should have the previous evidence available. Current conversation reconstruction preserves assistant prose but drops tool sources, which can encourage guesses or false denials about earlier results. Distinguish “what did you recommend?” (recall) from “does it carry vintage stock?” (verification). No cross-chat incidental memory resurrection. Keep full pages in bounded source storage, not every active prompt.

Test missing lookup, correct lookup with bad results, useful results omitted by budgeting, stale/ambiguous sources and correct evidence misread by synthesis separately. Add a small golden suite with fictional businesses and controlled geography/inventory; human-review real local requests without embedding their expected answers into routing code. Preserve page-access honesty.

## Stage 3 — spend spare memory only when it buys measured performance

Capture per-process physical footprint/RSS, Metal allocations where exposed, total pressure, compressed memory, swap/pageouts and thermal/power state before changes. Keep TTS, STT, search and the app running during realistic tests. All model layers already on GPU means extra free RAM cannot simply offload more layers. Memory capacity does not increase memory bandwidth or compute throughput by itself.

Run independent experiments, same model/context/sampling/questions:

| Experiment | Intended benefit | Gate |
|---|---|---|
| batch512/ubatch256 baseline versus 512/512, then 1024/512 if supported | Faster evidence prefill using more workspace | Median/p95 prefill improves with stable quality and acceptable memory pressure |
| Host prompt cache512 versus 2048 MiB | Save/restore states that exceed current cache; earlier observed state was about1419.7 MiB | Actual cache saves/restores and lower end-to-end time; not merely increased RAM |
| Compatible speculative decoding | Draft several candidate tokens and verify with target model | Exact pinned runtime/model compatibility, acceptance rate, target/draft time, useful output tokens/s and preserved quality |

Speculation is a hypothesis, not a promised win. Inspect this exact GGUF for supported MTP tensors or verify a compatible draft model/tokenizer from primary model/runtime documentation. Some methods need another artifact and additional memory. If unsupported or slower on Metal, stop that experiment; do not copy the Reddit MTP flags blindly. Prefer a small bounded trial and record draft acceptance. Never call a model-only decode speed increase a whole-app speedup if TTS contention or prefill cancels it out.

Do not raise context, change Q8 KV, replace weights and add speculation together. A Q4 quant of the same source checkpoint can be a separate quality/kernel-speed comparison; larger weight memory is not inherently faster. Do not requantize the current IQ3 file upward. Keep headroom for voice and macOS; select the fastest stable measured profile, whether it uses 25 GB or 28 GB. Do not change system memory limits to force 30 GB residency.

## Stage 4 — use more of the actual 256k model capability deliberately

First make history token-aware and preserve complete source/tool exchanges, then evaluate 8k and 16k with realistic occupied histories. Remove the hard 7k estimate cap coherently with actual tokenizer accounting, output reserve and evidence budget. Use block retirement to preserve cache reuse. Preserve corrections and recent relevant information; archived incidental chat remains outside routine retrieval.

If useful quality gains justify cost, evaluate 32k then 64k. Only then consider 128k/256k, updating profiles, request validation, UI, manifests and exact-budget tests together. The model's declared 256k capacity is confirmed, but peak memory, runtime limits, scaling behavior and effective recall at that length are not tested here. Measure needle retrieval, correction-following, relevance across topic changes, distraction, first-token latency and full-context rebuild cost. An empty large allocation is not a long-context evaluation.

Bigger context can improve access to supplied history; it does not make the model more intelligent, restore omitted records or provide durable memory. Keep Obsidian/durable important facts a separate future feature. Default to the smallest context that meets the desired continuity and search depth.

## Stage 5 — desktop app without waiting for a perfect model

Begin interface/lifecycle design now; build the first desktop shell after the retrieval correctness gates above. Do not wait for final personality, 256k context or a new weight choice. Do not combine shell migration with inference optimization benchmarks. A desktop window alone will not accelerate the same model.

Prototype Tauri 2 around the existing React/Vite frontend and a managed backend sidecar. Tauri officially supports bundling platform-specific external executables, including packaged Python API servers. Compare microphone permissions, streamed playback, GPU contention, startup/shutdown and installer behavior against Electron before finalizing; Electron is a reasonable alternative if consistent Chromium media behavior outweighs its footprint. Reuse the application core rather than rewriting it to get a window.

Current Windows blockers are substantive: AudioWorker explicitly rejects non-Darwin/non-arm64 and uses MLX; launch/install scripts assume macOS/Homebrew; SearXNG currently depends on a Docker service. Define platform adapters for model process management, audio providers, data paths and search-service lifecycle. Windows needs a supported STT/TTS implementation and validated llama.cpp backend for the user's hardware. A UI wrapper cannot make MLX run on Windows.

For the shell, use scoped IPC or a bound loopback service with a per-launch secret, explicit origins and owned child-process lifetime. Never expose unrestricted shell execution to page content. Test microphone access, autoplay, stop/barge-in, sleep/wake, quit with active inference, crash recovery, one instance and cleanup of temporary audio. Store chats in each platform's user-data directory. Preserve/export existing SQLite data with versioned migration and rollback.

Package native binaries per target architecture; no production dependency on a user's developer checkout, Homebrew or system Python. Model downloads should be resumable and hash-verified; do not silently bundle or replace huge models. Decide whether search is a managed local component or an explicitly configured remote service, considering installation burden, query privacy, reliability and cost. No forced Docker prerequisite hidden inside “desktop support.”

Deliver a Mac development app first, then a real Windows smoke-tested build with its audio backend. Sign/notarize Mac releases and configure Windows signing/installer/update trust before public distribution. Ask for signing accounts and distribution preferences only when those deliverables require them. A development shell can proceed without paid publication credentials.

## Acceptance and order

Implement stages 1–2 first. Require no invented local facts in the controlled suite, retained recent source references, correct tool choice on unseen local-query paraphrases, and no accidental lookup for quoted/negated search text. Compare the current two-inference search against direct retrieval using exactly the same evidence; report actual saved time and all failures.

Then run stage 3 as isolated experiments and stage 4 modest-context comparisons. Develop the stage 5 skeleton after the stable app contract is established, without blocking on every tuning experiment. Preserve accepted speech length and source depth throughout.

Record generation count, route/query, search/page/extraction stages, native cached/evaluated tokens, decode throughput, first useful text, first acknowledgment audio, first answer audio, complete answer and memory pressure. Report cold/warm, post-search and retirement cases separately. Tests must exercise app event handling as well as provider mocks. If agent loopback remains denied, save reproducible commands and mark live gates pending; never substitute test counts for live acceptance.

No implementation or runtime changes were made while writing this handoff. No main-branch push. Keep earlier checkpoint context, but this plan supersedes the assumption that the selected model's declared maximum context was unknown.

Primary references: https://github.com/ggml-org/llama.cpp/blob/master/tools/completion/README.md (batch/ubatch tradeoffs); https://github.com/ggml-org/llama.cpp/blob/master/docs/speculative.md (speculative decoding); https://v2.tauri.app/develop/sidecar/ (platform-specific bundled executables). Verify installed pinned runtime support rather than assuming current upstream options exist locally.
