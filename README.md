# IM · Echo

Native testing: double-click `Test Echo.command`, or follow [the test-session instructions](docs/TESTING_LLAMA.md). This uses isolated test data; native setup and acceptance are still pending.

**llama.cpp migration is staged, not activated.** The selected recovered model, preparation/benchmark commands, completed code and remaining release gates are documented in [the migration notes](docs/LLAMACPP_MIGRATION.md). Native installation and live acceptance are blocked in this execution session; the existing runtime remains selected. The older usage guide below describes that deployment.

A local conversation app for your M1 Max: your existing Ollama `echo`, automatic optional web search, push-to-talk, editable transcripts, and automatic spoken replies. Auto-speak defaults **on**, as requested. Search defaults **Auto**: Echo chooses whether a turn needs public web evidence. Nothing modifies your installed Ollama model or trains a model.

**Status:** implemented and runnable; Linux automated/browser verification passed. Actual Apple Silicon inference, Safari microphone recording, your installed `echo` model, and live SearXNG retrieval must still be verified on your Mac. See `TEST_REPORT.md` for the precise boundary.

## First launch on your Mac

Unzip this project into a permanent folder. Use Terminal inside the extracted `inner-monologue` folder.

Prerequisites:

- Native Apple Silicon, **macOS 15 or newer** for the pinned MLX speech stack; Python **3.12**; Node **22.12+** (Node 24 tested).
- Your existing Ollama installation, running, with the model named `echo`. IM never downloads another LLM.
- Docker Desktop installed and running for web search. Text chat and voice work independently of Docker.
- FFmpeg for microphone recording conversion.

If needed, install the command-line prerequisites with Homebrew:

```bash
brew install python@3.12 node ffmpeg espeak-ng
```

Open Ollama and Docker Desktop, then:

```bash
./scripts/first-run
```

This installs pinned dependencies, builds the UI, explicitly downloads the small local speech models and pronunciation resources, runs a synthetic audio smoke check, starts search, and opens **http://127.0.0.1:8765**. Downloads may take time and display progress. Dependency/audio preparation failures stop with an error. Optional search failure is shown and first-run still starts the app. If Docker is absent, search remains unavailable.

Alternatively, double-click `Setup.command`. On subsequent launches, double-click `Start.command` or run:

```bash
./scripts/start
```

If macOS blocks a downloaded command file, use the Terminal commands above. If executable permissions were lost while unzipping, run `chmod +x scripts/* *.command` first.

### Separate setup steps

Use these if you want to inspect a failure or control downloads separately:

```bash
./scripts/setup
./scripts/prepare-audio
./scripts/search-start
./scripts/start
```

Setup never installs or changes your `echo` model. Audio preparation downloads `mlx-community/Qwen3-ASR-0.6B-8bit`, `mlx-community/Kokoro-82M-bf16`, voice files, and the small English spaCy pronunciation model. This happens only through an explicit setup command. Normal inference sets Hugging Face offline mode. Preparation warms pronunciation resources and tests the same offline adapters used in the app.

First search setup pulls the official SearXNG image and writes its actual immutable digest to `.env`. Later starts reuse it. The generated secret/config and cached search data survive container restarts. JSON search is checked with a real Seattle golf-course query; container startup alone is not counted as success.

## Using Echo

1. Type a message and press Enter. Shift+Enter adds a new line.
2. Echo imports the selected model's saved system prompt on its first successful inspection. If there is no saved prompt, open **Settings → Echo’s personality prompt** and paste your actual finished prompt. There is no replacement personality hidden in the app.
3. Replies stream as text. Completed replies are synthesized locally and spoken automatically. The header toggle disables auto-speak; each completed reply also has **Play**. If the browser blocks autoplay, a visible Play button appears.
4. Leave **Search · Auto** selected for ordinary use. Echo can answer directly or request one focused search when it needs current/local/uncertain information. It resolves follow-ups from recent conversation rather than blindly searching your exact sentence. **Search · Off** disables retrieval for the selected mode; **Search · Now** explicitly searches one turn (with an optional query override) and then returns to Auto. Real source links appear under searched answers. “Snippet only” means reading that page failed.
5. Click **Record**, speak, then click **Finish**. On desktop you can also hold **Hold to talk** and release. A transcript appears in the composer for editing. Auto-send is an optional setting and defaults off. Recordings stop at 60 seconds.
6. **Stop** interrupts generation/transcription, cancels queued synthesis, and immediately stops playback. In-flight MLX inference may finish internally; its result is discarded. Starting another turn or recording also discards old audio.

Preferences are only saved through explicit Settings actions. You can enable, edit, or delete them. Deleting a preference stops its inclusion in future requests; historical chat text is retained until the conversation is deleted. Echo never silently rewrites its prompt from corrections.

**Save correction** stores a better answer separately for a possible future training set. Each correction is excluded from training export until you explicitly opt it in. Exported examples exclude the application prompt and retrieved documents, use only context preceding that reply, and redact common credential patterns. Review exports yourself: arbitrary secrets and private information cannot all be recognized automatically. No training is performed.

## What stays in context

Every Ollama chat call, including tool decisions and final searched replies, includes top-level `think: false`, one authoritative personality prompt, and your enabled preferences. It preserves the model’s own sampling defaults. Initial settings are 8,192 total context tokens and a 512-token output limit.

The input counter is explicitly a conservative UTF-8 byte estimate, not an exact tokenizer. It targets at most 7,000 input tokens, reserves response space and a margin, limits evidence to about 1,800 estimated tokens, and trims complete oldest conversation pairs. The prompt, enabled preferences, and current message are never silently discarded. If those alone exceed the budget, the app asks for shortening. Earlier messages remain saved and the UI shows how many old turns are outside active context.

Interrupted/failed/truncated replies stay visible but are excluded from future context as complete delivered answers. A response that hits the output limit is labeled. There are no automatic summaries yet. Ollama's actual `prompt_eval_count` is shown in optional timing details so the estimate can be calibrated on your Mac. Context limits still depend on the model honoring the requested runtime settings.

If Ollama emits a dedicated reasoning field despite `think:false`, IM reports a diagnostic. It never displays or speaks that reasoning. Tagged `<think>` content is also filtered, including tags split across network chunks. If the model omits its opening tag but emits a closing `</think>` or standalone `/think`, IM retracts the provisional prefix and keeps the answer after that marker. Older affected replies are cleaned for display/context/replay without overwriting their raw database history. Hiding reasoning is not a latency fix; check the installed model if this warning appears.

## How automatic search works

Echo receives a bounded `web_search` tool on each Auto turn when its Ollama model advertises native tool support. It can answer stable general knowledge, greetings, writing and math directly in one model request. If it chooses retrieval, the tool call supplies a concise standalone query. IM runs **one search maximum**, reads useful pages, and asks Echo for the final answer with tools removed. That final request includes the original question, relevant conversation, personality/preferences, and untrusted evidence; instructions explicitly ask for a natural answer that uses the evidence rather than a findings report. A fresh decision happens next turn; a prior search does not force future turns to browse.

“Why is Seattle rainy?” is general knowledge. “Which Seattle golf courses are open this Sunday?” needs current local evidence. These examples guide the model; they are not production keyword triggers. Native tool behavior and search judgment still depend on the installed model/template. Models without advertised native tools use a validated local JSON decision from the same model before the final reply; this compatibility path adds a model pass and is disclosed in the UI.

Search is independent of model thinking. All requests retain `think:false`. The duplicate-thinking-marker fix is included for both streaming replies and older saved replies.

Retrieval improvements: relevance-weighted ranking, off-topic removal, government/education authority bonuses only for relevant results, domain diversity, URL deduplication/tracking removal, concurrent DNS validation, and **two concurrent page reads**. Repeated normalized queries and public page text have a **two-minute, memory-only cache** with bounded capacity. Retrieval has a **12-second overall deadline**, including discovery/read work; that excludes model generation and speech. Discovery has an eight-second deadline and six-second HTTP timeout; each page read has a 3.5-second overall limit. These limits bound waiting, not promise a fast or correct answer on every query. Slow/blocked pages fall back to labeled snippets.

If Auto retrieval fails, IM visibly reports that failure and asks Echo to state that it could not verify the requested current/local details. It provides no fake sources or repeated search attempts. If every source is snippet-only, the UI says so. Explicit Search Now failures remain errors you can retry. A free upstream engine can still be blocked or rate-limited; ranking cannot repair missing evidence.

Search startup now tolerates a temporarily disconnected container, and first-run still launches local chat if optional search setup fails. For the app-generated SearXNG configuration, the update adds three-second default/five-second maximum engine timeouts without replacing your secret or image digest. Existing custom `outgoing:` settings are preserved. The next normal start applies the adjusted search configuration.

## Health and troubleshooting

```bash
./scripts/doctor
```

This checks the app, selected Ollama model, FFmpeg, installed audio dependencies, and an actual JSON search. Settings shows component availability. “Prepared” audio means the explicit setup smoke check finished, not that every microphone/browser combination has been tested.

| Symptom | What to do |
|---|---|
| Ollama unavailable | Open Ollama. Run `ollama list` and confirm `echo` is present. Match its exact name in Settings. IM does not alter or pull it. |
| Prompt missing | Paste your finished personality prompt into Settings. Prompt saves are versioned separately from Ollama. |
| Search unavailable | Start Docker Desktop, then `./scripts/search-start`. Inspect `docker compose logs` if JSON setup fails. |
| Search returns no results | Upstream free search engines may be blocked or rate-limited. Retry later or switch Search web off and resend. Auto visibly reports the failure and asks Echo to acknowledge missing verification; Search Now stops with an error. |
| No voice / model loading error | Run `./scripts/prepare-audio`. Check native `arm64` Python and macOS 15+. A failure does not remove the text reply. |
| Permission denied | Allow microphone access for localhost in Safari/Chrome and macOS privacy settings. Retry Record. |
| Recording is silent | Speak closer to the microphone. Silence and very short speech are rejected before ASR. Silence detection is a simple energy threshold, not a full speech detector. |
| Audio won’t autoplay | Use the visible Play button. Playback needs browser permission or a user gesture. |
| Reply stops early | Check the “response limit reached” label. Increase the editable output limit if appropriate. |
| Memory pressure | Stop other large models/apps. Reduce context first. Only your chosen Ollama LLM is used; there is one serialized native audio worker. Restart IM to unload its audio models. |
| Port already in use | IM prevents duplicate managed starts. Stop the existing instance first; it will not kill an unknown process. |

Generated audio expires after playback/cancellation; abandoned jobs are removed on startup and pruned when new jobs arrive (10-minute age, at most 32 retained jobs). Raw microphone files are removed after transcription, including failures. Speech jobs have a bounded queue; only one native inference process executes them.

## Shutdown and search management

Stop the foreground app with **Ctrl+C**, or from another Terminal in this folder:

```bash
./scripts/stop
```

This targets IM's managed process only. It never stops an Ollama process owned by you. Search is a separate persistent Docker service:

```bash
./scripts/search-stop
./scripts/search-start
```

Normal app startup restarts an already prepared search service if Docker is running, without pulling an image or performing setup downloads. To update SearXNG deliberately, stop it, back up `.env`, remove `.env`, then run `./scripts/search-start` to capture a newly pulled digest. This is a deliberate maintenance action, not an automatic update.

## Storage, privacy, and backups

Runtime data lives outside this project:

```text
~/Library/Application Support/InnerMonologue/
```

It contains `im.sqlite3`, versioned prompts/preferences/settings, the audio-preparation marker, and a temporary audio subfolder. Hugging Face model caches use their normal user-cache location. Search configuration is in ignored `search-config/`; Docker maintains a named search-cache volume. No chats, model weights, audio, or private prompts are included in the source archive.

The server binds only to **127.0.0.1**. Browser requests go to FastAPI; it calls fixed loopback Ollama/SearXNG services. Host/origin checks reject other websites and DNS-rebinding hosts. It has no remote login or multi-user authorization and is intended for your own trusted Mac. Another local process or person using your Mac can access a loopback service; ordinary OS account protections still matter.

Ordinary chat and audio run locally after preparation. In Auto, the model may send a chosen query to SearXNG’s upstream engines and fetch public pages when needed. Search Now explicitly does the same; Search Off disables it. Download/setup commands also need internet. There is no paid/cloud audio fallback. Retrieved pages are untrusted data; deterministic URL/DNS/redirect/MIME/size/time restrictions protect the page reader, and extracted content cannot run commands or write preferences. These controls do not make model answers fact-checked or eliminate every prompt-injection attempt.

Settings offers **JSON backup** of chats, preferences, prompt versions and settings, **Markdown export**, and an opt-in training-examples JSONL export. JSON backups contain private prompt/chat data and should be treated accordingly. For a full restorable backup, stop IM and copy the entire runtime data folder. To restore, keep IM stopped and replace its data folder with that backup. JSON export currently has no automatic import UI. Deleting a conversation cascades to its messages, sources, curated examples, and active cached audio.

## Development and verification

```bash
# From the project root after setup:
.venv/bin/pytest -q
npm test --prefix frontend
npm run build --prefix frontend
.venv/bin/python tests/startup_check.py
```

For Vite development, run FastAPI in one terminal and Vite in another:

```bash
PYTHONPATH=backend .venv/bin/python -m uvicorn im.app:create_app --factory --host 127.0.0.1 --port 8765
npm run dev --prefix frontend
```

Open `http://127.0.0.1:5173`. Do not add multiple Uvicorn workers or `--reload` while running native speech: the managed normal startup owns one audio worker. Vite proxies `/api` to FastAPI. Normal startup serves the production frontend directly.

Browser acceptance is an explicit test fixture with fake Ollama/search providers, never used by production startup. To reproduce, install Playwright in a temporary tooling directory, set `NODE_PATH` to that directory's `node_modules`, install its Chromium browser, then run:

```bash
.venv/bin/python tests/run_browser.py
```

The harness uses port 8765, so stop normal IM first. `IM_CHROMIUM_EXECUTABLE` can select an existing test Chromium. Browser screenshots are temporary test output only.

### Real-Mac acceptance

1. Run `./scripts/doctor`. Confirm model inspection and an actual JSON search work.
2. Open Settings and verify that the imported prompt matches your installed `echo` prompt. In a fresh chat ask for a concise response and confirm the installed Ollama version respects the explicit prompt and `think:false`. The app does not modify the installed model to perform this check.
3. Have a ten-turn conversation, including two web searches and several microphone turns. Check saved source links against the retrieved pages. Stop once during generation, synthesis and playback.
4. Record **“Echo, Seattle, and M3 screws.”** Review the actual transcript rather than expecting perfect accuracy. Export a recording yourself if you want to run the command-line timing smoke check:

   ```bash
   ./scripts/smoke-audio /absolute/path/to/recording.wav
   ```

5. Record cold/warm transcription, first text, synthesis-ready and playback latency using the UI timing details. Audio-ready timing is not a measured acoustic “first audible” latency. Measure actual first audible output by observation on the Mac.
6. Check `memory_pressure` and `sysctl vm.swapusage` before/after voice turns. Measure process memory with Activity Monitor or `top`. No target latency or memory-pressure claim is made before these measurements.
7. Test Auto with a greeting, a basic knowledge question, a Seattle-specific current question, then “thanks.” Confirm only the current/local question searches and its answer fits the conversation. Repeat a local text/voice exchange with Search Off and internet disconnected. Auto search failures must be visible and acknowledged.

## Layout and extension boundaries

- `frontend/src/`: React chat, settings, source rendering, capture/playback, SSE parser.
- `backend/im/app.py`: loopback API and turn coordinator.
- `backend/im/db.py`, `migration.sql`: SQLite schema, persistence and crash recovery.
- `backend/im/context.py`: request assembly, context budget, reasoning/speech filtering, training-export redaction.
- `backend/im/providers/`: Ollama and SearXNG/page-reader adapters.
- `backend/im/audio_worker.py`, `audio.py`: single spawned worker and FFmpeg normalization.
- `scripts/`: installation, explicit preparation, startup/shutdown and diagnostics.
- `tests/`: provider fakes, backend tests, browser/startup acceptance.

The OpenAPI schema is available at `http://127.0.0.1:8765/openapi.json`. The POST chat route emits framed SSE events `status`, `sources`, `text_delta`, `text_replace` (to retract an unclassified prefix after an orphan thinking marker), and exactly one terminal `done` or `error` while connected. Stop/disconnect closes the upstream request. Reusing a client turn ID returns HTTP 409 rather than duplicating the message. Reopen the conversation to recover saved state; a mid-stream disconnect is not resumable token streaming.

Dependencies are pinned in `requirements.lock`, `requirements-audio.txt`/`requirements-audio.lock`, and `frontend/package-lock.json`. Audio pins were cross-resolved for Python 3.12/macOS 15 arm64 and inspected against the published wheel APIs; execution still needs Mac verification. Setup also records the Mac's actual audio environment in ignored `.audio-resolved.txt`.

Deferred: multi-search/deep research, arbitrary tool execution, summarization, live Obsidian indexing, wake words/full-duplex audio, sentence-level TTS, character cards, personality training/LoRA, brain UI and humanoid-face hardware integration. Existing adapter boundaries support that work later.

## Primary implementation references

- [Ollama chat API](https://docs.ollama.com/api/chat)
- [Ollama tool calling](https://docs.ollama.com/capabilities/tool-calling)
- [SearXNG outgoing timeouts](https://docs.searxng.org/admin/settings/settings_outgoing.html)
- [Ollama thinking behavior](https://docs.ollama.com/capabilities/thinking)
- [MLX Audio Python quickstart](https://github.com/Neywa-Labs/mlx-audio/blob/main/docs/getting-started/quickstart-python.md)
- [MLX Audio published releases](https://pypi.org/project/mlx-audio/)
- [SearXNG container setup](https://docs.searxng.org/admin/installation-docker.html)
- [SearXNG search API](https://docs.searxng.org/dev/search_api.html)


## Performance repair (November 2026)

Saving the personality prompt in IM Settings applies to the next submitted message, without a restart. An already running reply keeps the prompt it started with. Editing the Ollama Modelfile separately does not overwrite IM's saved personality.

The performance repair keeps the native-tool system prompt and tool schema identical across search decision and synthesis, reserving room for evidence before the decision. It reduces evidence to at most 1,200 estimated tokens, retains complete history turns, and trims old turns on four-turn boundaries where possible. This trades some older active history for fewer changes to the prefix. Stored chats are not deleted, and no automatic summary/memory model runs. The 7,000-token figure is a conservative application input estimate, not a GPU memory threshold or an exact tokenizer count. Actual context allocation remains the selected num_ctx.

Search discovery is bounded to six seconds (HTTP timeout four seconds); the two parallel page reads each get 1.5 seconds. The overall retrieval deadline is eight seconds. These are retrieval budgets, not total reply latency promises. Shorter waits can miss slow pages; snippets stay labeled and missing evidence is acknowledged. App-generated SearXNG settings use outgoing 2-second default / 3-second maximum timeouts. Custom outgoing settings are preserved.

The native final call still receives the same tool schema for cache compatibility, but any additional requested tool call is rejected without executing a second search. The non-native structured decision fallback still needs a separate model pass; this repair does not claim to remove that cost.

Open Timing beneath a reply for route_seconds, discovery_seconds, page_seconds, model_load_seconds, prompt_processing_seconds and answer_generation_seconds. Model duration fields describe the final model pass; route_seconds covers the initial decision. Use these to distinguish network delay from loading, prompt processing and generation. Cache reuse and personality consistency must still be evaluated with the actual model.

For a safe diagnostic while IM is running:

```bash
.venv/bin/python scripts/performance.py
```

It prints model metadata, loaded-model memory information and macOS memory/swap information. It does not read the chat database, run generation, change settings, or print your personality prompt.


## 4096-token Auto-search budget repair

Auto search previously reserved 640 estimated tokens for a hypothetical tool call even for greetings. Combined with a two-bytes-per-token text estimate, this rejected the supplied long Echo personality at a 4096 context setting while Search Off worked. The repair reserves 160 estimated tokens initially and charges any excess against the actual validated tool call before final synthesis. The estimate now uses three bytes per ASCII token and two bytes per non-ASCII UTF-8 token, plus message overhead. It remains an estimate, not an exact model tokenizer count; the separate 512-token safety margin and output reservation remain in place. Prompt and enabled preferences are retained unchanged. Very large prompts/preferences can still exceed the available budget.

This fixes request admission. It does not establish live-model personality compliance, factual accuracy, or a measured speedup.


## Search answer handoff repair

This supersedes the earlier schema/prefix reuse experiment. Native tool planning remains available in Auto, but the final answer is now an ordinary chat request containing bounded untrusted evidence and the original question, with no tool schema and no tool-call transcript. This prevents the app from inviting another tool call during synthesis. Unexpected tool calls are still rejected rather than executed. There is no additional rewrite model pass. A normal native searched turn still uses a routing pass plus an answer pass.

The user's saved personality is included verbatim at the end of the system message after app mechanics and preferences. This is prompt organization, not a guarantee of model compliance. Explicit requests to check/search Reddit, use recommendations from/on Reddit, or see what Reddit recommends add site:reddit.com and filter evidence to Reddit domains. If Reddit evidence is unavailable, the app does not substitute unrelated websites and claim Reddit recommended them.

User-measured example at context 4096: direct text reply 1.77 seconds; searched text reply 8.43 seconds, comprising 2.19 seconds routing, 2.98 seconds retrieval, 1.44 seconds final input processing and 1.78 seconds answer generation, plus small overhead. Voice readiness took approximately another 1.05 seconds. These are measurements from BEFORE this handoff repair, not claimed speedup measurements.

The supplied Activity Monitor screenshots show mostly green pressure with a brief yellow spike and swap increasing from 2.52 to about 3.42 GB. Memory remains a constraint but does not alone explain the measured multi-stage delay. No speech backend, model, saved personality or context-size setting is replaced by this update.
