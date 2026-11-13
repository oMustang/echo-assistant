# Test conversation fixes — 11 November 2026

Implemented after inspecting the live test database and native runtime log. Restart the test app to load Python changes: Ctrl+C in its Terminal, then reopen `Test Echo.command`. Start a fresh conversation for a clean behavior comparison. The selected model and inference allocation profile are unchanged.

## Findings and changes

- The saved personality was 4553 characters and explicitly requested a lone `.` when conversation stopped. It also included several golf/robot examples. A revised 1743-character personality is saved as a new version in the **testing database only**; prior versions remain available. Source: `ECHO_TEST_PERSONALITY.md`. It retains brevity/casing but removes the silence instruction and golf-heavy examples, and clarifies topic changes and hypothetical design preferences.
- Deterministic routing matched mere mentions of search while missing rain, course-specific facts and short retrieval follow-ups. It now distinguishes retrieval discussion from commands, resolves bounded follow-ups using recent public lookup requests, and stops resolution after substantive topic changes. Search off still wins. The 15 transcript-derived control cases improved from 5/15 with the pre-edit router to 15/15; this is a narrow routing regression set, not a general semantic accuracy claim. Router median in that control was 0.016 ms.
- In legacy context assembly, current evidence previously received only half the remaining mandatory space. It now reserves up to 650 estimated tokens before retaining history. Long personality/current-message overflow remains an explicit error; neither is silently truncated. The shorter personality makes more evidence/history space available.
- The stored Reddit snippets actually contained community boilerplate and another user's question, not named recommendations. Those excerpts could not support a store recommendation. The code now retains page-read exception categories in turn telemetry and allows more Reddit results through host diversity limits. No claim that full Reddit access is fixed: live retrieval must be retested, and blocked/empty pages can still yield only snippets.
- Answer rules explain that snippet content can support explicit facts, that retrieval status is per-turn, and that prior assistant claims do not establish current capability. Retrieval-discussion turns receive a bounded prior application-status audit rather than a guessed new lookup. These instructions require model evaluation; they are not a factuality guarantee.
- Per-turn timings, routing reason, retrieval status and page error categories are now persisted in additive `turn_metrics` rows, linked to assistant messages and deleted with them. Old turns cannot retroactively supply missing search/end-to-end timings.

## Observed timing baseline

Across 21 native requests in the test log, including initial requests:

| Native stage | Median | p95 | Maximum |
|---|---:|---:|---:|
| Prompt processing | 1.371 s | 4.829 s | 12.431 s |
| Answer decoding | 0.539 s | 1.038 s | 1.879 s |

These are native stage timings, not end-to-end/search/audio latency; median stages must not be added to claim a measured median response. Logs show observed checkpoint reuse. The shortened prompt is a proposed prefill improvement; no after-change live speedup is claimed.

Diagnostics: `diagnostics/conversation-analysis.json` and `diagnostics/routing-comparison.json` (private, ignored by Git).

## Live tests

With the updated test app running, in another normal Terminal:

```sh
cd ~/Desktop/inner-monologue
./scripts/replay-conversation
./scripts/replay-conversation --live-search
```

First command uses synthetic evidence with the real model; second uses real retrieval. Both use an isolated regression database, copy the current test personality, and save answers/timings under `benchmark-results/`. They do not replace user chat history. Fixture names, weather and hole lengths are fictional and must not be treated as real facts. The script uses deterministic sampling to compare integration behavior; it does not measure the current interactive model-default sampling policy or audio latency.

Manually test the same cases in the UI: weather → rain → check; course-specific question directly; discussion about search without a new lookup; denim Reddit evidence; robot design after unrelated conversation. Inspect source excerpts rather than judging relevance from result titles alone. Review unsupported answers, unnecessary questions and topic contamination separately from latency.

This agent session cannot execute native requests: direct socket connections to 8081/8765/8888 return PermissionError errno 1 even though listeners are visible. The full native replay remains pending execution in an allowed session or normal Terminal. Automated regression tests pass; model-quality and post-change latency remain unmeasured.


## Latest topic and short-term context correction

The next transcript exposed a separate referent bug: the stored public query was `West Seattle Golf Course Okay, search for it`, despite an intervening denim-store request. The resolver prioritized any old supported entity over the newest user request. It now uses the latest request and only its paired sourced answer; it cannot jump back to an older sourced golf answer. “Find a ... store” routes to retrieval immediately. “Salvage denim” and “selvegde” are narrowly normalized to “selvedge” in public denim queries, not rewritten in the archived transcript.

The test database had zero saved-memory records. Default context now uses only the last four exchanges, plus relevant explicitly saved facts. It does not retrieve incidental older transcript matches or past assistant research. Full archive recall remains an explicit legacy control for comparisons. Existing transcripts and saved records are preserved; Obsidian writing remains unimplemented and deferred.

The test-session personality has a new version requiring a short single-sentence default, with detail only on explicit request, no closing offers and no guessed hole par/hazards. Model compliance still needs a fresh live check after restarting Python. No output is silently cut into a shorter claim.

## Semantic routing and spoken conversation (supersedes example-specific fixes above)

The native provider now performs a bounded structured intent pass over original recent dialogue. It selects answer, search or clarification and generates a standalone public query. Grammar-constrained JSON and application validation limit it to one search; invalid, truncated or cancelled plans cannot execute a lookup. This replaces the keyword router on llama.cpp. The old router remains only for the legacy provider and compatibility tests. No denim, golf, weather-retry or brand-specific substitutions run on the native path.

The test launcher now selects compact context instead of resetting it to legacy: original recent dialogue stays chronological, old evidence packets retire, and current evidence gets its own bounded allowance. Unanswered user turns survive interrupted assistant replies. Explicit saved facts remain separate from incidental archive recall. There is no Obsidian integration yet.

The saved test personality and shared application rules now request natural spoken prose, usually one or two sentences, without lists, headings, closing offers or a rigid word quota. Detail can expand conversationally; explicitly requested written artifacts can use appropriate formatting. No post-generation rewrite, hard sentence truncation or answer-specific factual patch is used. This is prompt guidance, not a guarantee of model compliance.

The intent pass adds inference overhead and can affect prompt-cache reuse. Its full duration is recorded as route_seconds separately from search and answer stages; no speedup is claimed. The latency benchmark wrapper now forwards the native semantic-planning capability, so it measures the real path rather than silently using the old router.

Run `./scripts/evaluate-conversation` while the test server is up. It evaluates varied unseen domains, topic changes, ambiguous references, quoted instructions, direct conversation and spoken formatting using the real model. It writes actual responses and timing under benchmark-results, performs no web searches and writes no chat messages. Query meaning, factuality, conversational quality and privacy still require human review; format checks and mocked contract tests do not establish these. Use the existing replay with --live-search for full retrieval testing.

Live execution from this agent remains blocked: the native listener exists, but socket.connect returns PermissionError errno 1. Test-profile prompt/settings are installed; restart Test Echo.command to load Python changes. The latest automated suite validates integration and failure behavior, not live model quality or latency.

## Recovery: one native speech/tool request

The two-pass planner was measured adding 4–6 seconds, followed by full answer-prefill cache misses. The native path now generates a direct answer or a single web_search call in the first request. Only tool requests add retrieval and a grounded continuation. Search off rejects tools, malformed/multiple calls cannot execute, and continuation disables further tools. Native template/token budgeting includes the tool declaration; retirement preserves the complete current user/tool exchange. The older semantic planner remains available only to compatibility/evaluation callers, not the native interactive path.

The installed test prompt strongly prefers 3–12 words and fewer than 20 for ordinary speech. There is no word limiter, sentence truncation or lowered generation ceiling. User-requested detail and necessary qualifications can expand naturally. Restart the owned test app to load the Python change.

A selectable q8-4096-cache1024 profile permits measuring the previously observed prompt-state capacity problem without silently changing the default memory allocation. It has not been live benchmarked. Warm-cache reuse can still be disrupted by context retirement or post-search representation changes; restoration of the earlier speed is not yet established.

Contract tests cover one-generation direct speech, a two-generation search continuation with matched tool IDs, disabled/invalid tools and preservation of a current tool exchange during budget retirement. Live compatibility, selection quality, cache reuse and latency remain pending: this agent's socket connection to the running native server returns PermissionError errno 1. Use scripts/replay-conversation and its --live-search option from an allowed session before promoting the change. Mocked tests are not native acceptance.
