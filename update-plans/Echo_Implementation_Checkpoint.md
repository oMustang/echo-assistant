# Echo implementation checkpoint — November 11, 2026

Active plan: Echo_Sol_Search_Depth_Progress_Speech_and_Context_Plan.md.

Current stage: stages 1–2 implemented provisionally, plus per-request inference telemetry from stage 3. Live acceptance remains pending. Do not describe the entire plan as completed.

Changes:
- Turn-scoped search_progress event and fixed short acknowledgment speech job; active-turn validation and no arbitrary text input. Frontend synthesizes/plays concurrently with retrieval, then queues the final answer. Epoch cancellation prevents stale final playback. Progress synthesis failures do not discard the final answer.
- Three concurrent page reads with 3.5 s inner/4.2 s outer enrichment deadlines; tables preserved, common feedback-form tails removed, coherent paragraph/label passage selection instead of 900-character slices.
- Native answers use page evidence, excluding snippet-only results. Empty evidence is reported honestly. This can produce more honest failures on inaccessible pages; source/domain specialization and alternate candidates are still needed.
- Test evidence budget set to 900 estimated tokens; no weight/context/KV change. Default and settings validation updated accordingly.
- Both native requests now produce persisted inference_requests records with purpose, wall time, native usage and timings.

Verification: run backend pytest, frontend tests/build and diff check. Live socket connection to 127.0.0.1:8081 still fails with PermissionError errno 1. No live speed/audio/quality claim is warranted. Latest backup before changes: local-backups/20261111-093539-502850. Existing unrelated working-tree changes preserved. No production cutover performed.

Next work in order:
1. In an allowed runtime session restart the owned test app; test progress audio cancellation, mute, no overlap/duplicate, and GPU contention. Review actual two-request timing records.
2. Complete stage 2: primary-source preference, structured date/attribute extraction, historical-weather rejection, Reddit comment access where available, page adequacy and alternate-candidate reading, and adaptive evidence budgeting against the complete rendered continuation. Current paragraph selector is lexical; it does not verify dates or entailment.
3. Stage 3: compare cache profiles, connection reuse and prefix stability; report audible and final-answer timing separately. No claimed speedup yet. Fix independent frontend playback/cancellation edge cases if live tests reveal them.
4. Stage 4: token-aware recent dialogue and 8k/16k/32k occupied-context tests. Current four-exchange cutoff and 7k input cap remain; do not simply allocate 128k/256k.
5. Stage 5: verify a same-checkpoint Q4 artifact before downloads/comparison. Keep current IQ3 weights as baseline; no candidate has been downloaded or evaluated here.

The five-hour allowance percentage is not exposed by available tools. This checkpoint is saved proactively, not because a measured 1% threshold was reached. Preserve it when continuing and update the stage and verification results.

## Streaming speech/prefix update — November 11, 2026

Latest authorized proposal: Echo_Streaming_Speech_and_Warm_Chat_Investigation.md.
Backup: local-backups/20261112-055744-313984.

Implemented: server-owned expiring speech segments keyed to turn and conversation; custom model search introduction replaces the generic phrase when available; sentence segments from the grounded searched answer reach an ordered frontend playback queue during generation. No arbitrary speech text is accepted from the client. Complete direct answers use that queue once their direct/tool classification is known. Final auto-speak does not repeat segmented answers. Epoch checks stop stale playback and sequence the introduction before the answer. There is no word cap or lowered generation budget.

Native user messages now keep the same raw-text representation when moving into history; date/mode metadata lives in the stable system prefix. Recent history retires four exchanges in a block, retaining four to seven between retirements. Archived chat and saved memories remain intact. Native tool history still needs a persistent canonical representation after searches; no claim of perfectly stable post-search prefix or measured latency improvement.

Verification: 174 backend tests, 4 frontend tests, frontend production build, Python compile and diff check pass. Audio failure test now injects a deterministic failure instead of depending on a real MLX process to fail inside 200 ms. Live socket access still fails PermissionError errno 1.

Pending live gates: actual custom introduction audio, sentence joins, cancellation/barge-in, TTS/LLM GPU contention, warm prompt/cache counters and audio latency. Direct auto-mode speech currently waits for the first generation to establish whether it is an answer or tool request; generic early direct speech requires a reliable early response-type commitment. Do not speak arbitrary provisional factual text simply to claim full streaming. Grounded-answer sentence streaming is implemented, not universal token-by-token speech. Audio worker transport remains complete WAV per segment. No cache-size increase was made without live memory measurements.

## Speech event collision fix — November 11, 2026

Fixed the event helper's positional parameter name from kind to event_name, allowing speech-segment payloads to carry their own kind (search/answer). Previously every speech segment raised TypeError; searched turns failed before retrieval, and direct turns failed before completion, excluding their assistant replies from subsequent history.

Added app-level ASGI regression coverage for direct and searched turns, requiring emitted speech segments, completed persisted replies, actual retrieval dispatch for the searched case, and retention of the completed assistant response in the next model request. Both cases reproduced failure before the fix and pass afterward. Backup: local-backups/20261112-060608-961503. No prompt/personality or historical message status changes; no push or service restart.

## Default early search acknowledgment and protocol protection

User direction supersedes custom-introduction speech: remove the model-written search preamble and use “Let me check.” The prompt now requests immediate tool calls without introductory prose. Native SSE emits a tool_started signal at the first actual tool-call delta; the default acknowledgment is queued then, rather than waiting for complete query arguments. Explicit always-search mode queues it before inference. Auto mode cannot honestly identify a search before the model chooses the tool. A final-call fallback covers providers that expose no early signal, with exactly-once announcement.

Model-authored search content is not sent to TTS or included as the assistant tool-call preamble. Protocol detection rejects common leaked tool markers in direct/grounded prose before speech segments are created. Malformed calls remain non-executable; no attempt is made to guess a query from jargon. This is targeted protocol defense, not a proof against every possible malformed string. Ordinary visible text still streams.

The fixed phrase's WAV is cached in bounded process memory per voice/speed after its first successful synthesis; subsequent acknowledgments reuse it. First use still incurs TTS and all audio obeys the existing ordered queue/cancellation epoch. No browser-voice substitution or extra acknowledgment model call.

Verification: 181 backend tests pass, including early once-only announcement and leaked protocol rejection; compile/diff checks pass. Native loopback remains denied (PermissionError errno 1), so actual first-audio latency and native tool-selection quality are pending live verification. Backup: local-backups/20261112-061453-883667. Restart the owned test app to load changes. No prompt word cap or model/context changes.

## Response-time-first plan implementation

Active handoff: Echo_Sol_Response_Time_First_Plan.md. Backup: local-backups/20261112-064701-735643. Desktop/context/weight scope remains deferred.

Implemented Steps 2–4 at code level:
- Exact normalized sentence deduplication before passage selection and compact evidence budgeting. Archived original excerpts remain intact. Firefly archived fixture: 1850→721 characters; four repeated deal phrases→one. Estimated text cost637→257; these are not native token counts or measured latency. diagnostics/response-time-evidence.json holds the offline result.
- Conservative standalone explicit-query parser. Qualifying commands start retrieval without model query generation, then use one grounded generation. Pronoun references, quoted/negated requests and common private/mixed narratives stay on semantic routing. No broad local-venue keyword trigger. Existing default acknowledgment is queued before this work.
- Local-business verification instructions strengthened without adding a classifier. Compact prior source excerpts are attached as attributed historical evidence alongside their own assistant reply, not freshly verified facts or a changing system prompt. Native exact-budget fitting still applies. This can change the first prefix after a search; real cache behavior needs measurement.
- Selectable q8-4096-u512 and q8-4096-cache2048 profiles prepared for independent Step5 experiments. Defaults unchanged; do not claim either is faster.

Regression coverage includes direct-query generation count, blocked ambiguous/private cases, preservation of distinct numbers/qualifications during deduplication and attributed recent source availability. Exact dedup deliberately avoids merging merely similar contradictory facts. The parser is narrow and not a general semantic privacy classifier; requests outside its safe shape use the native model.

Live Step1 baseline and Steps5–7 measurements are blocked by sandbox socket.connect PermissionError errno1 to 8081. No first-text/audio speedup or local-search model-quality pass is claimed. Next: run live baseline/candidate replay, normal and indirect local requests, then isolated profiles with voice active; collect first-answer audio and median/p95. No main push or automatic runtime restart. Keep this unfinished measurement status visible.

## User correction: arbitrary searches only

The user rejected recognizable-command shortcuts. Removed search_fastpath.py and all runtime command-parsing bypasses. Every native request now uses the same model-driven answer/tool path, including explicit commands. No canned search queries or production lookup fixtures are used. Evidence deduplication and bounded recent source recall remain topic-independent. The response-time plan explicitly withdraws its Step3 bypass. Regression tests require several unrelated utterances to reach the model unchanged and dispatch the model's emitted query, not a parsed request. Future optimization must reduce generic prefill, decode, evidence or audio overhead; never game familiar requests.


## 2026-11-11 live search implementation checkpoint

Backup: local-backups/20261112-072020-323569. Implemented complete imperative query dispatch with a single grounded generation, shared retrieval/audio path, all-four candidate page fetches, coherent evidence/table selection, domain relevance bonus, fetch failure/query metrics, optional Brave web discovery (disabled by default), repeatable fresh-cache live harness with incremental artifacts, and browser segment/TTS/playback marks. No pushes. Brave API key absent; standard API is account-linked with up-to-90-day query retention. User chose to keep Brave optional and improve local retrieval first; Brave remains disabled. No Brave request sent.

Backend suite: 199 passed before final added table test; added table/Brave/response tests 16 passed. Frontend build and four tests passed. Final 42-turn fresh-retrieval run in progress: benchmark-results/20261112-072600-conversation-replay. Earlier exploratory runs 072132 and072243 include superseded evidence selection; do not present them as final acceptance. Original baseline071529.

Still to measure: Brave comparison (key/preference needed), browser first audible answer and cancellation, controlled ubatch/cache server profile comparisons. Current server remains unchanged while live application is running. Early speed gains do not establish accuracy: current run includes wrong metric qualifier and suspect local geography. Keep these as failures in review.

Final batch completed: 42 turns, zero application failures; substantive answer-quality failures remain (see review.md). Final backend suite200 passed; frontend build/four tests passed. Brave stays disabled per user response. Context stays4k per user. Native batch/cache experiments and audible timing remain pending. No runtime profile change or push.

Latest evidence-selection check073210: 14 turns, explicit completed first-text median4.98s, one protocol failure blocked from speech. Quality acceptance NOT achieved. Latest report records conflated prices and missing local recommendations. Browser/profile experiments remain pending. Added three-relevant-paragraph ceiling (budget, not response cap), preserved table units, and strong spoken brevity/qualifier/source-authority preference. Tests200 pass.

Root cause audit saved: Echo_Search_Root_Cause_Audit.md. Structural table-row dedup, table-window budgeting and quoted-empty-question fallback fixed;205 backend tests pass. Application grounding still unreliable. User steered away from individual book examples toward general architecture; stop fixture-specific iteration and use identical-evidence prompt/model comparison next. Brave disabled;4k unchanged. No push.


## 2026-11-12 autonomous rebuild outcome
See RUN_STATE.md and benchmark-results/search-rebuild-20261112/REPORT.md. Backups verified/restored to temp; two opt-in retrieval designs implemented, actual upstream rate limits prevented live acceptance. Current/Unsloth27B identical-evidence comparison did not justify model replacement. Model/profile original,4k. Sole SearXNG Brave upstream authorized; API disabled.213 backend tests, frontend build/four tests pass; headless playback/cancellation tested, cached acknowledgment~71ms. Original test app running8765 with chats intact. Goal not achieved; no accurate five-second search claim. Resume from report, not by repeating completed model downloads.
