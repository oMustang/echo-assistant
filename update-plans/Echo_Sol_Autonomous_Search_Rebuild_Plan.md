# Echo: autonomous search rebuild

Execution brief for Sol, written November 12, 2026. Revised after user-approved review: require different retrieval designs, time-box investigation, and limit conclusions to tested configurations. Supersedes the implementation order in previous search/latency plans. Read Echo_Search_Root_Cause_Audit.md for findings, then execute this plan. Do not start heavy tests or implementation merely because this file exists; the user intends to start the run tomorrow.

## Execution outline

1. Back up code, both chat databases and configuration; prove the restore works.
2. Measure today's failures with a fixed baseline and unseen test questions.
3. Give identical intact evidence to different prompts/models to identify the cause.
4. Rebuild discovery, page reading and evidence selection around verified coverage.
5. Make answers grounded and short without adding an always-running critique model.
6. Pass accuracy checks first, then reduce latency and verify actual speech timing.
7. Leave a working test app, a rollback switch, reproducible results and an honest verdict.

## Objective and working agreement

Deliver a materially more reliable local search assistant, then minimize time to a correct spoken answer. A fast refusal or wrong answer does not satisfy the objective. Five seconds to useful speech is a target to measure, not a promise. Keep ordinary conversation fast and natural. Strongly prefer one spoken sentence under20 words; no hard word cutoff.

The user authorizes autonomous implementation, local experiments, necessary open-model downloads within the bounds below, isolated test databases, backups, and restoring the selected test configuration. No further routine design approvals are needed. No pushes, merges, production promotion, account creation, purchases or hosted model calls. Brave API remains disabled. During execution the user explicitly allowed the existing SearXNG Brave web-search upstream, preferably as the sole working engine. Keep chat/history/personality local; only necessary public query details may leave for web search. No CAPTCHA bypassing or pretending self-hosted metasearch is anonymous. No desktop work or context expansion: use4k for comparisons.

Use arbitrary subjects. No query-specific shortcuts, business/book names in runtime rules, saved answers or benchmark lookups. A general complete-explicit-query bypass is permitted. Tests may contain known answers; runtime must not know the fixtures. Preserve all existing uncommitted work. Do not spawn agents unless separately authorized.

## Step 1 — make and prove the fallback before editing

**Do:** Inspect repository instructions, git status, currently running processes and test/production paths. Save a run identifier, starting source/config hashes and a checkpoint. Ensure model access works. If a user's request is active, do independent preparation until idle; never terminate an unidentified process.

Run scripts/backup once for production and once with IM_DATA_DIR pointing at the testing directory. The script currently backs up only its selected SQLite database. Verify that both backups exist and use SQLite's backup API, not a raw copy of a live database. Save an additional inventory/archive of ignored but required configuration and artifacts: runtime/model manifests, test profiles, prompt/settings, search-engine configuration, .env if present, model/voice locations and hashes, and the audit/benchmark files needed for comparison. Keep credentials private with restrictive permissions; never print them. Do not duplicate large model weights unnecessarily or treat stale PID files as restorable state.

The backup must include the dirty working tree and untracked implementation files, not merely a git commit. Record deletion state too; a tar of existing files alone does not record tracked deletions. Save git status/diff and a complete source inventory.

**Verify:** Check archive hashes, restore source and each database into a temporary directory, run SQLite integrity_check, and verify chat/prompt/settings counts. Write exact rollback commands and paths to a RESTORE.md in the backup set. Restoration must preserve any newer chats in another backup first and restore with Echo stopped. Test restoration in the temporary directory; do not overwrite active data.

**Gate:** Do not edit until backup and restore verification pass. If they fail, fix the backup first. Keep the original GGUF, server binary and current test profile intact throughout the run.

## Step 2 — build a trustworthy baseline and test set

Use the actual native provider and application path, not evaluate_conversation.py's old classifier path. Extend the existing replay harness as needed. Save every completed/failed turn immediately so usage exhaustion does not lose work. Record the exact model identity, template, sampling, reasoning setting, context, source version and server flags.

Prepare at least24 diverse tasks, with a separate development set and at least12 held-out tasks not used to tune implementation. Include explicit and implicit lookups, conversational references, topic changes, quoted/negated search language, neighborhood constraints, dates/hours, price tiers, ordered tables, measurements and genuinely missing evidence. Include ordinary conversation controls. Keep most subjects different from previous bagel/denim/Flashman examples. Treat disputed book-order expectations as questions to verify, not ground truth supplied by conversation.

For fixed-evidence tests, preserve full source snapshots and construct independently checked answer requirements. Use synthetic documents for unambiguous structural tests, clearly labeled synthetic, plus real source packets. For live tests, manually audit source-backed facts and task completion; don't trust the tested model to grade itself. A supported statement can still be wrong if its source is unreliable—record both source support and external plausibility/verification.

Run one excluded startup warm-up, then the baseline. Clear local retrieval caches for fresh-query tests; mark upstream caching as uncontrolled. Save raw results, fetched text, selected evidence, exact input packet, query, answer, errors and timings. Keep this material private locally. Distinguish request-to-first-text, first useful sentence, first answer audio and completion. Acknowledgment audio never counts as an answer.

**Deliver:** A baseline table and failure classification: routing / discovery / fetch / extraction / evidence selection / model grounding / speech. Include failures in totals, not just successful requests. Repeated trials measure variability, not extra independent questions.

## Step 3 — isolate the cause before selecting the replacement design

Run a controlled prompt/model experiment with IDENTICAL intact evidence and questions. Bypass live search here. Native-tokenize to prove evidence fits; no silent truncation or passage selection between conditions.

Compare current model with:

A. A short grounding prompt, fixed evidence and the question.
B. Echo's production prompt/context, the SAME fixed evidence and question.

Use the same sampling, reasoning mode, output allowance and history content where applicable. Keep a no-history subset to isolate prompt overhead, and a separate fixed-history subset. Alternate execution order so cache/temperature effects don't consistently favor one condition. Verify the model's native chat template/tool protocol against its actual metadata; filename branding alone is insufficient. Inspect raw output and stop handling for protocol leaks.

Then repeat A/B on one reference local model if available. First inventory local files. If downloading is necessary, choose only a documented, publicly praised Qwen3.8-27B quantized variant comparable to the current model, from an authoritative model publisher or established GGUF conversion with traceable base revision. This restriction was added by the user during execution; earlier9B diagnostic results are ineligible for selection. Verify current model card, license, architecture/template compatibility and digest; don't guess a nonexistent name from earlier Reddit suggestions. Prefer a standard instruction model over another unexplained modified/abliterated variant for this reference. Use the same base at a stronger quant if it fits; otherwise explicitly label base-model and quantization differences as confounded.

Download at most one reference model, at most20GB, and only with sufficient disk reserve after download. Load one model at a time on this32GB Mac. Do not delete current weights, force macOS memory limits or knowingly run sustained swap. If no suitable model fits those limits, finish current-model A/B and report reference comparison unavailable; continue retrieval work that the evidence justifies. Don't spend the whole run hunting models.

**Decision:**
- Clean evidence works but production context fails: simplify prompt/context construction and eliminate competing instructions.
- Both prompts fail on the current model but reference passes: adopt the reference in the isolated test profile if latency/memory are acceptable.
- Fixed evidence works but live search fails: prioritize replacement retrieval/evidence preparation.
- Several causes coexist: fix each demonstrated layer. Do not call a model change the solution to corrupt evidence.

## Step 4 — compare different retrieval designs, then implement the winner

Do not assume SearXNG must remain the chosen retrieval path. The old implementation is the baseline, not the default winner. Compare at least two substantially different candidate designs on the same development tasks:

- **Candidate A: improved metasearch and direct page reading.** Healthy-engine selection, concurrent bounded fetching, structured extraction and request-aware evidence selection.
- **Candidate B: an alternative discovery/evidence strategy.** Verify current documentation and availability, then choose a permitted approach that changes how relevant evidence is obtained—for example an independent public search index through a permitted interface, or source-directed retrieval that resolves relevant official domains and searches/reads those sites directly. It must handle arbitrary subjects, not a fixed catalog of sites or query categories. Merely switching one SearXNG engine, changing timeouts, or rewriting the same module does not count as a substantially different design.

Both candidates must retain local answer generation and comply with the user's privacy/account constraints. No Brave API activation, paid account, hosted summary service or unauthorized scraping. Existing SearXNG Brave upstream is allowed by later user instruction. They may share fetch/extraction code so the experiment tests discovery/evidence strategy rather than unrelated implementation changes. Record differences and limitations explicitly; a source-directed design must expose failures to resolve a relevant source rather than guess domains.

Select Candidate B during the initial reconnaissance budget. If no permitted alternative is usable without credentials, document the concrete unavailable options and continue Candidate A; do not pretend two designs were tested. Leave the missing comparison explicit in the verdict. Keep the original path available for rollback. Select a candidate only through measured task accuracy, evidence quality and latency—not novelty or attachment to the existing stack.

Implement the selected design as follows:

Keep the old implementation selectable as a fallback. Add a versioned retrieval interface returning query, provider health, candidates, fetched documents, provenance, evidence and explicit failure states. Avoid another stack of phrase-specific rules inside spoken_turn.py.

1. **Resolve intent once.** Complete explicit public requests dispatch immediately. Implicit/contextual requests use the model's existing tool decision, with chronological recent context. Don't add an unconditional classifier call to every chat. Preserve already supplied location/entities and distinguish quoted discussion from a request.
2. **Discover with healthy engines.** Benchmark current configured SearXNG engines on varied fresh queries. Exclude suspended/throttled engines from the hot path, maintain bounded cooldowns and one deliberate fallback. Prefer accessible relevant official sources and credible reporting. Measure engine/candidate quality as well as HTTP latency. Do not silently substitute Brave/cloud summaries.
3. **Read concurrently.** Fetch a bounded candidate pool, replace failed fetches within a total deadline and retain completed useful pages when another times out. Avoid waiting for every slow page if enough evidence is already available. Keep public-URL/DNS/redirect safety checks. Expose HTTP failures instead of calling everything an empty search.
4. **Preserve document structure.** Keep headings with their paragraphs, table labels with rows, units/price tiers with numbers, names with addresses, and chronological order. Scope deduplication to where repetition is actually redundant; repeated rows in different tables are meaningful. Remove navigation before ranking. Preserve raw source text and each transformation for audit.
5. **Select evidence for the request.** Replace blanket word overlap and equal-per-source slices with coherent evidence units and a request-aware budget. A citywide page is not automatically evidence for a neighborhood. An ordered-list question needs its predecessor/successor, not only matching titles. Use a small local reranker only if measured quality gains justify its total latency; lexical retrieval can propose candidates but cannot certify truth. Avoid unconditional LLM summarization before the answer.
6. **Represent coverage honestly.** Distinguish no results, unreadable results, irrelevant readable results, partial support and sufficient support. 'Fetched text' is never equivalent to 'answered question'. Bounded fallback retrieval should be triggered by a missing requirement, not by generic uncertainty or a second always-on model call.

Keep an initial retrieval deadline of roughly6seconds including fallback; tune from measurements. A deadline must not erase already completed evidence. Don't lower it merely to make failed answers faster. Engine selection and early completion must apply to unseen subjects.

**Deliver:** One inspectable evidence packet with source URLs, section labels, selected spans and unmet constraints. Grounding stages must see actual evidence, not a confident success flag hiding missing facts.

## Step 5 — make the answer depend on evidence, then restore personality

Use the prompt/model experiment to choose the answer configuration. Separate conversational style from factual requirements. Earlier assistant guesses are not evidence. Ask for clarification only when a needed detail is truly absent. Missing facts require a brief truthful limitation; don't invent a store/title/number to be helpful.

Evaluate a single-generation answer contract that retains internal claim-to-source references or supporting spans while producing short natural speech. Validate that references/spans exist; this checks provenance, not truth or entailment. Never claim string matching proves an answer correct. Keep protocol/internal fields out of speech. Do not add a second model merely to shorten or critique every answer.

Compare any structured-output contract against plain grounded generation for latency and reliability before retaining it. Do not force JSON if it breaks streaming or adds more overhead than it solves. Only release answer speech once the corresponding segment is safe to speak. Fixed cached “Let me check” should start at search dispatch without blocking retrieval.

**Gate:** No invented entities, unsupported numeric claims or tool syntax in accepted evaluation replies. Correct abstention on deliberately unanswerable evidence is a pass for honesty; inability to complete an answerable live task remains a failure. Strong under20-word preference, no hard cutoff, no canned list-heavy voice.

## Step 6 — prove quality, then optimize measured latency

Run held-out tasks only after a candidate design is chosen. Keep model and evidence conditions fixed for paired performance tests; run fresh live queries separately. Repeat core cases three times, alternate configurations, and report small-sample uncertainty. Never select only good runs.

Provisional engineering targets (chosen for this experiment, not user-specified guarantees):
- At least90% task completion/correctness on answerable held-out cases.
- At least95% support for externally checkable answer claims and requested constraints.
- No fabricated entity names, exposed tool protocol or false claims that a search ran.
- Correct short abstention on insufficient-evidence cases; report coverage/refusal rate separately.
- No material ordinary-chat regression (report both first text and audio).

These thresholds are engineering gates for this small test set, not promises of general reliability. Review borderline cases manually against sources. A model-generated correctness score is not acceptance evidence.

Once quality passes, target5seconds median to a correct first spoken answer on fresh searches. Report full reply time and tail behavior too. If voice cannot be exercised, record text results and explicitly leave audio acceptance pending. Test actual browser playback, acknowledgment/answer ordering, interruption and protocol suppression; performance marks alone aren't proof.

Optimize only measured work: unnecessary query generation, repeated input, evidence bloat, slow candidate waits, then native prefill. Compare ubatch256/512 and prompt cache512/2048MiB one at a time with the selected model and saved evidence. Restart only owned idle test processes; restore original profile after each failed candidate. Track memory pressure/swap and audio contention. Do not enlarge context, promise faster decoding from extra RAM, or add speculative decoding without compatibility evidence and a separate measured case.

**Decision:** Prefer the most accurate usable design, then the fastest among designs that pass. If an accurate local answer takes longer than5seconds, report that tradeoff instead of sacrificing accuracy to hit the number.

## Step 7 — leave a working test app and a clear verdict

Run appropriate backend/frontend checks and end-to-end live tests. Re-run affected checks after changes, not the entire suite repeatedly without cause. Preserve artifacts and record exact code/model/profile identities. Make the chosen implementation selectable and document one-step fallback to the old search path.

If acceptance passes, leave Test Echo ready with the selected test configuration, verify health and one live turn, and tell the user how to start/restart it. Do not change the production model or push to main. If the current application is active, preserve its chats and stop/restart only after verifying ownership and idle state.

If acceptance fails after the budgeted diagnostic matrix and at most two substantial redesign candidates, keep the last working configuration selected, leave experimental work reviewable, and report precisely what failed. Do not endlessly tune prompts or quietly ship a worse candidate.

Conclusions must name the tested model, quantization, prompt, retrieval design, task sample and settings. Two failed candidates do not establish that local inference, this Mac, Qwen generally, or the user's desired experience is impossible. Say “these tested configurations did not meet the targets” and identify the untested alternatives. Likewise, one successful small evaluation does not establish reliability on all random requests. Separate demonstrated causes from hypotheses and resource-limited omissions. Failure to meet a target is an experimental result, not completion of the user's underlying objective.

Final deliverables:
- Verified backup location and tested RESTORE.md.
- Implemented retrieval design and selected fallback switch.
- Prompt/model comparison with identical evidence.
- Before/after table: correct answers, unsupported claims, abstentions, first text, first audio, completion and memory behavior.
- Failed examples, source snapshots and reproducible commands.
- Clear verdict: keep the tested current configuration, select a measured reference/candidate configuration, or report that the configurations tested in this run did not meet the requested tradeoff. Do not generalize the latter to all local setups.

## Phase budgets and early working candidate

Use a four-hour active-work budget for the first autonomous run, within the user's previously mentioned five-hour allowance. This is a planning ceiling, not a claim about remaining account usage or a guarantee the session will have that much time. Record actual elapsed time. Default phase budgets:

| Phase | Maximum active elapsed time | Required output |
|---|---:|---|
| Verified backup, environment check and inventory | 20 minutes | Restorable backup and baseline identity |
| Compact baseline and initial prompt/model diagnosis | 35 minutes | Failure classification, current-model A/B, selected retrieval designs |
| Implement and exercise Candidate A | 45 minutes | First working candidate through the application path |
| Implement and compare Candidate B | 45 minutes | Second distinct candidate or documented access/feasibility limitation |
| Held-out quality evaluation and justified refinement | 50 minutes | Audited results and selected configuration |
| Measured speed/speech checks, fallback verification and handoff | 45 minutes | Final report, runnable test setup and restore instructions |

Aim to have the first working candidate by minute100. Do not consume the investigation phase assembling an exhaustive benchmark or hunting models. Start with a representative subset, preserve it, and expand to the full task set for candidate acceptance. Required backup verification and truthful result reporting take precedence over the timetable; if either needs extra time, reduce optional work and record the change.

Reference-model selection/research is limited to15 minutes within diagnosis. A model download may run alongside independent CPU/lightweight work, but it must finish and verify within30 minutes elapsed; otherwise stop/preserve a resumable partial download and continue the current-model experiment. Never load a second large model concurrently. Finish the reference comparison later in the run if doing it earlier would prevent the first working retrieval candidate. If it remains incomplete, label it incomplete rather than postponing the entire rebuild.

Hardware tuning is optional in this first run and must fit the final phase. Skip it if accuracy still fails or the report/rollback/speech checks would otherwise be squeezed out. Do not spend the run testing native flags while evidence quality is poor.

At each phase boundary, checkpoint and move forward. Carry unfinished optional experiments into the report; don't silently extend the run or repeatedly revisit earlier phases. If the four-hour budget is reached, finish saving artifacts and leave the known working configuration selected. Report completed and pending steps without claiming the entire objective is achieved. A later user-authorized continuation resumes from the checkpoint.

## Hands-free execution and checkpoints

Start by reading this file and the checkpoint. Work through the steps without asking about routine choices. Keep a RUN_STATE.md with current step, completed artifacts, active owned processes, selected configuration, blockers and next exact command. Update it after every phase and roughly every20minutes. Put durable results under benchmark-results/<run-id>/, not only /tmp. Save tests incrementally and record failures.

The usage percentage is not exposed reliably. If a real usage warning appears, checkpoint immediately; do not invent a remaining percentage. Before an imminent limit, stop owned experiments cleanly and leave the test launcher in a known state. Never kill unrelated processes, delete chats or overwrite the original backup.

If the agent is restarted, verify existing process state and resume the checkpoint rather than repeating completed tests or downloading weights again. Missing optional API credentials are not a reason to stop local work. No scheduled execution has been created by writing this plan.

## User's launch message for tomorrow

“Execute the revised update-plans/Echo_Sol_Autonomous_Search_Rebuild_Plan.md within its phase budgets. Make and verify the backups first. Work autonomously, keep Brave off and context at4k, use live tests with held-out random subjects, and prioritize accuracy before timing. Do not push to main. Keep a resumable checkpoint and leave me a working test configuration plus measured results.”
