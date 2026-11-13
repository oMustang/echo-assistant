# Echo: response time first

SUPERSEDED: Follow Echo_Sol_Live_Search_Latency_Plan.md. The user now explicitly permits direct dispatch of complete search instructions, across arbitrary subjects. The older restriction below is retained as history.

PREVIOUS USER CORRECTION: All searches must be treated as arbitrary/unseen. Step 3's command-parsing bypass is withdrawn and removed. Use the same native model-driven query path for all requests. Do not optimize runtime behavior for fixtures, known queries or recognized command phrasing. Reduce general inference/evidence overhead instead.

This replaces the implementation order in Echo_Sol_Retrieval_Performance_Memory_and_Desktop_Plan.md. Desktop packaging is deferred. Larger context, different weights and speculative decoding are also deferred until the changes below are measured. This turn writes the plan only.

## What we are fixing

The measured search took 11.84 seconds:

| Work | Time | Proposed change |
|---|---:|---|
| Model writes a search request | 2.95 s | Skip this model call when the user already supplied a clear search query |
| Search and read pages | 1.47 s | Keep the working page reader initially |
| Model reads the evidence | 4.02 s | Remove repeated passages before sending evidence to the model |
| Model writes the answer | 3.31 s | Keep the short-answer preference and speak complete sentences as they become available |

We found the same Firefly announcement repeated FOUR times in the evidence. These first two fixes target real work we can eliminate. They do not depend on changing models or using all available RAM.

## Step 1 — record a small baseline

**Sol does:** Run 12 fixed conversations on the current model: four ordinary replies, four clear standalone search requests and four local recommendations/follow-ups. Repeat each three times. Include the known Firefly duplicate case as a saved evidence fixture so changing internet results do not distort the comparison. Run real searches separately.

**Measure:** Time to first answer text, first answer audio, complete answer, search duration, and number of model calls. Measure “Let me check” separately: it does not count as the answer. Record cold startup separately from warm runs.

**Deliver:** A short before table. Preserve slow and failed requests. If live model access is blocked, say so and leave measured acceptance pending—do not replace it with mocked-test numbers.

## Step 2 — remove duplicate evidence

**Sol changes:** `backend/im/providers/search.py` and evidence selection in `backend/im/context.py`.

1. Remove repeated paragraphs and sentences from extracted page text before choosing passages.
2. Keep one complete copy of each fact, including its subject, date, amount and qualifications.
3. Keep different or conflicting facts separate. Keep the original full extraction in source storage for inspection.
4. Send the deduplicated passages into the answer request. Do not replace page reading with snippets or add another model to summarize pages.

**You should notice:** The same useful answer starts sooner after a search.

**Pass condition:** The Firefly fixture contains one copy of the repeated announcement in the actual model input, retains all requested facts, and requires fewer evaluated tokens. Live prefill and end-to-end time must improve before claiming a speedup. At the observed speed, eliminating 200 input tokens would roughly save 1.65 seconds of prefill; that is an estimate to test.

## Step 3 — start clear explicit searches without asking the model to write a query

**Sol changes:** `backend/im/providers/spoken_turn.py` and the retrieval dispatch path.

1. For a standalone instruction such as “Search for the new ASTS and Firefly partnership,” extract the supplied search subject and start retrieval immediately.
2. Queue the default “Let me check” at dispatch. Use its cached audio when available.
3. After evidence arrives, call the model once to answer. Currently this path calls the model twice.
4. Keep semantic resolution for “search for that,” ambiguous locations, mixed/private narrative and requests requiring earlier conversation.
5. Quoted instructions, “don't search,” and discussion of the search feature must not execute searches. Never trigger simply because the word “search” appears.
6. Keep message/template formatting consistent so the saved model call does not cause an equally expensive cache miss.

**You should notice:** Clear search commands begin work immediately and finish sooner.

**Pass condition:** Clear explicit-search tests show exactly ONE model generation, successful retrieval, correct queries and no private-context leakage. Compare the same saved evidence with the old path. This targets the measured 2.95-second first call, but the actual net saving must be measured.

## Step 4 — fix missed local searches without slowing every conversation

**Sol changes:** The existing first-generation tool instructions and recent evidence retention. Do not add an always-running classifier model.

1. Local recommendations and uncertain business details must use current evidence. “A good bagel shop in U District” should not receive invented businesses or geography.
2. Use an established location from recent dialogue; ask only when location is actually ambiguous.
3. Retain compact source-backed facts from recent searches so “What about that shop?” does not lose the evidence immediately.
4. Distinguish remembering a previous recommendation from verifying a new claim about inventory, hours or location.
5. Test unseen businesses/categories as well as denim and bagels. Do not hard-code those names or requested answers.

**You should notice:** Fewer wrong direct answers and fewer repeated instructions to “actually search.”

**Pass condition:** Local-recommendation cases use relevant sources or briefly acknowledge missing information. Ordinary chat still uses ONE model call and its warm latency does not worsen materially. A search that needs a second corrective turn is counted as a failure, even if the initial wrong reply was fast.

## Step 5 — test two memory settings, one at a time

Only do this after Steps 2–4 are measured. Keep the model, 4k allocation, sampling and voice fixed.

**Test A: prompt-processing batch**
- Baseline: batch512 / ubatch256.
- Candidate: batch512 / ubatch512.
- Compare evidence-prefill time and answer latency with TTS running.
- Keep the candidate only if it consistently improves time without memory-pressure or quality regressions.

**Test B: prompt cache**
- Baseline: 512 MiB.
- Candidate: 2048 MiB.
- Test search → follow-up → ordinary conversation. Confirm actual saved-state reuse.
- Keep it only if those turns get faster. More allocated RAM is not itself a win.

**You should notice:** Faster processing or fewer slow follow-ups, if the hardware benefits.

**Pass condition:** Show baseline/candidate median and p95 timings plus memory pressure and swap. Do not aim for 30 GB usage. Keep enough headroom for voice and macOS. Revert settings that only increase memory use.

## Step 6 — verify the speaking path actually reduces waiting

**Sol does:** Check the existing sentence playback with timestamped events, rather than assuming it works because text streams.

1. Record first generated text, first complete spoken segment, TTS start, audio ready and playback start.
2. Verify the default search acknowledgment occurs once and does not delay retrieval.
3. Verify answer sentences play in order as they become available, without reading tool syntax, repeating text or overlapping audio.
4. If speech is the remaining bottleneck, fix the measured queue/transport delay next. Do not add blanket synthesis work to every turn.
5. Preserve the strong under-20-word preference; no hard word cutoff or second shortening model call.

**Pass condition:** Demonstrate lower first-answer-audio latency, working interruption/cancellation, and no extra model call. Report direct speech separately from searched speech; do not imply all direct replies already support early playback.

## Step 7 — show the result before expanding scope

Sol returns this table with actual measurements:

| Case | Before first answer text | After | Before first answer audio | After | Correct answer? |
|---|---:|---:|---:|---:|---|
| Ordinary chat | | | | | |
| Clear search command | | | | | |
| Local recommendation | | | | | |
| Follow-up after search | | | | | |

Initial targets, not promises: recover approximately 1-second warm ordinary first text where cache reuse permits; bring the saved-evidence Firefly case from 8.52 seconds to first answer text toward 5 seconds or less. Keep the quality/depth of the answer. Report p95 and cold/retirement exceptions alongside medians. If a target is missed, identify the remaining measured stage rather than declaring success.

Only after this report decide whether a different quantization or compatible speculative decoding is worth testing. No desktop work in this plan. No 128k/256k expansion while response time is the priority.

## Context answer, for reference

The loaded GGUF declares 262,144 tokens (256k). The current server uses 4,096. Increasing that allocation is about how much supplied information fits; it does not automatically increase tokens per second. Keep 4k during these speed comparisons so results remain attributable to the changes above.

## Working rules for Sol

Back up first. Implement and test each step independently. Preserve the user's current chats, model and accepted voice. Do not push to main. Keep a checkpoint stating the completed step, measured results and next step. The five-hour allowance percentage is not exposed by the available tools; never claim to know it. Save checkpoints proactively and stop cleanly if an actual usage limit is reached.
