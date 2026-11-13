# Echo: measured live search and latency work

Follow this plan before the earlier response-time plan. User clarification: a complete explicit search instruction may go directly to retrieval. This applies to arbitrary subjects; no saved answers, query-specific rules or warmed known searches. Ambiguous follow-ups still require context resolution. No push to main.

## 1. Establish the live baseline

Use `PYTHONPATH=backend .venv/bin/python scripts/live_latency_investigation.py` with the native test server running. This invokes the real application chat handler, model and web retrieval with an isolated database and the saved test personality/settings. The first conversational turn is warm-up and excluded. Keep its timing separately. The script saves answers, evidence and application metrics in `benchmark-results/*-conversation-replay`; capture stdout for retrieval stage traces. It does not measure browser playback or microphone latency.

Extend this runner to accept external case files and repeat counts. Save each result immediately, including failed turns, rather than only at completion. Record actual native model/server settings and source snapshots. Add browser playback timestamps separately. Do not use `evaluate_conversation.py` as the acceptance test: it invokes an older intent path. Keep production sampling for the main test; a fixed-seed run can be a separate controlled comparison. Existing replay forces temperature zero and seed 42, so label its baseline accordingly.

Run at least 12 diverse cases three times, including new subjects chosen after implementation. Distinguish fresh retrieval from page/query-cache hits; do not repeat the same query to claim a random-search speedup. Test ordinary chat, complete explicit searches, implicit local recommendations, topic switches, contextual follow-ups, quoted and negated search requests. Repeated saved-evidence tests measure inference changes separately from internet variability. Report medians and individual failures; do not present a small sample's p95 as a reliable tail estimate.

## 2. Remove unnecessary query generation for explicit requests

In `providers/spoken_turn.py`, allow a complete explicit search instruction to dispatch its supplied public request directly. Minimal command-wrapper removal is enough; do not run another model to rewrite an already usable query. Cover several command forms rather than one fixture phrase. The general automatic tool route remains for implicit requests and references such as “search for it.” Do not trigger on discussion, quotes or negation. If completeness is uncertain, fall back to context resolution.

Queue the cached “Let me check.” at dispatch without awaiting TTS. Build one grounded answer request after retrieval. Share retrieval, evidence assembly, sanitization, cancellation and telemetry between both routes. Do not invent assistant/tool-call history that the model did not emit; use a stable, attributed evidence packet appropriate to the direct route. Measure native cached/evaluated tokens: eliminating one call can change prefix reuse, so subtracting its duration is only an estimate.

Pass: arbitrary complete explicit requests use one generation, no model-written query, relevant retrieval and supported answers. Existing automatic conversations still work. Compare paired saved-evidence runs plus fresh live queries. The recorded bad bagel turn spent 4.53 seconds generating a tool call before retrieval: this is meaningful work to remove.

## 3. Fix evidence acquisition before tuning answer wording

`Search.enrich` currently fetches only the first three candidates. If they reject access, candidate four is returned as a snippet and then discarded. Replace failed candidates with remaining candidates within a bounded total retrieval deadline. Fetch concurrently, preserve URL safety checks, expose HTTP status/failure reason and source counts. Stop only once sufficient relevant full-page evidence is available; one irrelevant page is not success. Do not return to snippet-only answers.

Improve general source selection: an official organization's page should outrank ticket resellers for its own admissions/hours, provided it matches the request. Current `.gov`/`.edu` bonus does not identify ordinary official sites. Make relevance to requested entity, location and question explicit. Avoid unconditional extra model calls or repeated search rounds. Any fallback query must remain general and measurable, with a strict budget.

Distinguish discovery empty, fetch blocked, fetched-but-irrelevant and usable evidence. “Search came back empty” is inaccurate when pages were found but could not be read. Keep failure messages short and truthful.

Pass: blocked top-ranked pages do not hide a usable remaining candidate. Official facts come from relevant authoritative evidence where available. A source list alone does not count as successful retrieval.

## 4. Preserve facts while reducing evidence prefill

Inspect the exact packet sent to the model, not just the archived excerpts. Existing deduplication already runs; do not claim it as a new speedup. Selection in both `search.passages` and `context.relevant_excerpt` can lose structure. Keep each business name, address, neighborhood and supporting claim together as one coherent entry; preserve table labels, price categories, dates and qualifications. Remove navigation and irrelevant entries before inference, but do not globally shrink the evidence budget until it breaks answers.

The historical bagel answer fused “Mt. Bagel” with “801 26th Ave E” into “Bagel 801.” Its source was a citywide list rather than demonstrated neighborhood matches. Geographic constraints must be satisfied by evidence; do not silently substitute nearby areas. If nothing suitable is verified, say so briefly. Use the existing generation to enforce this; no second critique/shortening model call.

Measure evidence tokens, native evaluated tokens, prefill time and supported facts retained. Test unrelated businesses, admissions tables and factual lookups so this is a structural fix. Aim initially to remove 200–300 irrelevant evaluated tokens on heavy cases; observed ~110–130 tokens/s makes that roughly 1.5–2.7 seconds, subject to actual cache behavior.

## 5. Measure the remaining hardware limit

Keep 4k context, current model and voice fixed. Compare ubatch256 against ubatch512 with otherwise identical settings and saved evidence. Next test prompt-cache512MiB against2048MiB on search-follow-up sequences. Retain a setting only if live measurements improve and memory pressure/swap remain acceptable. More RAM usage alone does not improve decode speed.

Recorded decode is ~13–14 tokens/s. The historical 65-token bad answer took 4.88 seconds just to generate. Preserve the strong under-20-word preference and sentence playback; do not impose a hard word cutoff. If query bypass, coherent evidence selection and batch tuning still miss the target, report the remaining prefill/decode floor before proposing a separate model/quantization or supported speculative-decoding experiment. Do not promise five seconds from settings alone.

## 6. Acceptance report and speech timing

Save per-turn request, generated query, source URLs, selected evidence, answer, search failures, model-call count, cached/evaluated/output tokens and stage times. Manually review relevance, factual support, location constraints, follow-up correctness and spoken brevity. Mark failure to answer as a task failure even when appropriately cautious; score honesty separately. A fast wrong answer never passes.

Report time to first useful answer text, completion, and first answer audio separately from acknowledgment. Browser test must record acknowledgment playback, first answer segment, synthesis ready, playback start and cancellation; backend ASGI cannot establish audible latency. Confirm no tool protocol, repeated segments or overlapping speech.

Target: roughly five seconds to useful searched answer where retrieval succeeds, while explicitly reporting first-audio and completion times. Warm ordinary replies should retain their current low latency. Publish before/after rows for unseen requests and list regressions. If the target is missed, identify the remaining measured stage. Preserve artifacts and checkpoint after each step; do not declare completion from mocked tests or fixtures alone.

## 7. Compare search providers without giving away conversation history

User is open to a different search setup if it improves latency and privacy. Keep model, personality, history and final synthesis local. Send only the necessary public query to an external search provider. Self-hosted SearXNG still sends queries to upstream engines; it is not an offline index or a guarantee of anonymity. Free Gemini summaries are not an untracked local service: Google unpaid API terms permit content use for improvement and human review. Do not make scraping its consumer UI a dependency.

Compare the repaired SearXNG path with Brave Search API/LLM Context as an optional evidence provider, if the user supplies a key. LLM Context is extracted evidence, distinct from an externally generated final answer; audit returned text, URLs, freshness, provider data handling and evidence token counts. Ordinary API privacy and enterprise zero-retention terms differ: do not promise no logging. No provider account or purchase has been created.

Use unseen queries across several categories, rotate provider order and compare discovery latency, usable-evidence latency, evidence completeness and total time to correct answer. Keep provider experiments separate from query bypass to attribute gains. Current live baseline has retrieval ~1.3–2.5 seconds versus ~2.6–3 seconds for query generation plus several seconds of model prefill: a provider switch alone does not remove those inference costs. Never adopt a provider solely on its marketing latency claims.

Baseline artifacts: benchmark-results/20261112-071529-conversation-replay/review.md, runs.jsonl and retrieval-trace.jsonl. Warm-up excluded. Ordinary fresh-chat first text ~0.39–0.73 seconds; useful evidence-bearing searched replies ~9.35–9.73 seconds, and several searches failed the actual task. This is one exploratory run, not acceptance completion.
