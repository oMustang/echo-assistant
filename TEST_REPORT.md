# Automatic-search repair batch — 2026-11-09

This batch includes the earlier duplicate-thinking-marker fix and replaces the sticky forced-search toggle with Auto / Off / one-turn Now. Auto uses native Ollama tool calling when advertised; otherwise the same local model makes a strict JSON retrieval decision. All requests keep top-level think:false. Search evidence is sent into a final reply-generation request with the original question, recent conversation and personality. Tools are removed for that request, and at most one search executes per turn.

## Verification of this batch

- **84 backend tests passed**. New cases cover direct answers without search, focused tool queries, context-aware follow-up plumbing, no sticky search on “thanks,” single-search cap, unsupported/invalid tool rejection, explicit failure acknowledgements, non-native JSON routing, every request's thinking flag, tool-schema context overhead, ranking, query/page cache reuse, concurrent two-page reads, and startup disconnect retries.
- **Four frontend tests passed**; TypeScript and Vite production build passed.
- **26 browser assertions passed**, zero page errors, at desktop 1440×1000 and phone 390×844. The production UI was driven against explicit fake providers, including actual Auto tool-use and follow-up branches, Now returning to Auto, and streamed orphan-marker replacement. Rendered layouts inspected.
- App-only startup **0.625 seconds** in this Linux run; built frontend served, duplicate startup blocked, clean SIGINT shutdown.
- Native search needs one model request for direct answers and two when a search is used. Non-native compatibility adds a local decision pass; its warning is visible.
- Network retrieval is capped at 12 seconds total; discovery at eight seconds (six-second HTTP timeout), concurrent page reads at 3.5 seconds each. These are configured ceilings, not measured target-Mac speed. Two-minute query/page caches avoid repeated engine requests and reads.
- Startup shell syntax checked. Actual Docker/SearXNG behavior, engine availability, query quality from Dash’s Echo model, M1 Max generation/voice latency and real speech remain target-Mac checks. Provider fakes verify control flow, not semantic intelligence or live result accuracy.

## Remaining practical limits

The model can still misjudge whether it needs search or choose a poor query. Relevance ranking and authority bonuses are heuristics, not fact checking. Blocked/slow free engines can produce sparse evidence; shorter timeouts may exclude slow useful sources. Snippet-only sources are labeled, and complete Auto search failures are disclosed to both UI and model rather than treated as verified findings. Search Off is available. This is one-search assistance, not deep research.

The update installer supports the original archive and the earlier thinking hotfix, validates code hashes before writing, backs up replaced files, preserves chats/preferences/model weights, and adjusts only app-generated search timeout configuration while preserving its secret and pinned image. The next normal start restarts search when this configuration was adjusted. No dependencies or model downloads are required.

The reports below describe earlier builds and are retained as history.

---

# Thinking-marker hotfix verification

This patch fixes orphan `</think>` and standalone `/think` leaking into both text and speech, and revokes any provisional prefix streamed before that marker. It handles split network chunks and cleans legacy assistant replies on read/replay without rewriting the original database content.

- **60 backend tests passed**, including every two-chunk boundary, one-character chunks, bare/whitespace/case variants, intentional repetition preservation, path text preservation, orphan marker without an answer, SSE replacement reconstruction, persisted final answer, speech cleanup, and legacy-context projection.
- **Four frontend tests passed** and the TypeScript/Vite production build passed.
- The browser harness now includes an orphan-marker regression case. A new browser run could not complete in the current runtime because Chromium was blocked from creating a process singleton socket. The original browser results below are historical, not a claim that this patched build was reverified in Chromium.
- Actual installed Ollama behavior and Mac speech output still require testing on Dash's Mac. This patch cleans model output; it does not claim to disable reasoning that an Ollama model/template continues to generate.

---

# IM v0.1 verification report

Build date: 2026-11-09 (America/Los_Angeles). Target: Dash's M1 Max, 32GB unified memory, macOS 15+. Execution environment: Linux x86_64, Python 3.12.14, Node 24.22.1.

## Results actually observed

| Check | Result | What it establishes |
|---|---|---|
| Backend suite | **46 passed** | Persistence, prompt import/versioning, preference removal, context trimming, evidence boundaries, provider payloads, cancellation, source/curation cascades, request validation, audio limits/failure, serialization, secret-pattern redaction |
| Frontend unit suite | **4 passed** | SSE framing at every character split, CRLF framing, citation-map linking and no double linking |
| TypeScript + Vite production build | **Passed** | The typed frontend compiles and production assets are generated |
| Chromium browser acceptance | **21 assertions passed**, zero page errors | Chat/send/reopen, source citations, invalid citation left unlinked, settings/prompt/preferences, light/dark theme, corrected examples, generation interruption, stale synthesis discarded, microphone denial, responsive sidebar and no horizontal overflow |
| Visual inspection | **Passed** | Rendered desktop 1440×1000 and phone 390×844 views inspected in dark/light; no overlapping composer or offscreen controls observed |
| Actual app startup (without test providers) | **0.52s** to settings readiness in this Linux run | Production frontend served; duplicate managed startup blocked; default auto-speak true; missing Ollama/search/audio shown accurately |
| Graceful shutdown | **Passed** | SIGINT exited cleanly and removed managed PID file |
| Ten-turn integration conversation | **Passed with provider fakes** | 20 messages persisted, two search turns executed through the adapter contract |
| Audio dependency resolution | **Passed, cross-platform dry-run** | Python 3.12/macOS 15 arm64 wheel dependency set resolves; Darwin Metal backend explicitly constrained |
| Published audio APIs | **Inspected in mlx-audio 0.6.5 wheel** | Qwen `load(...).generate(..., language='English')`; Kokoro `load_model(...).generate(text,voice,speed,lang_code)` and result sample rate |

The browser test uses explicit deterministic providers in `tests/ui_server.py`; production startup never imports them. Browser microphone-denial and delayed-synthesis tests exercise UI control flow, not real microphone recognition or acoustic playback. Audio normalization/silence/size/duration tests run FFmpeg against actual WAV data. Audio serialization uses controlled futures to test queue ownership without pretending MLX ran on Linux.

The normal app's health endpoint correctly reported Ollama unavailable, search unavailable, FFmpeg installed, and audio setup needed on Linux. Those were not counted as provider successes.

## Not tested here

- Dash's actual `echo` model, its exact imported system prompt and saved sampling defaults.
- Installed Ollama version honoring an explicit system message as the single authoritative prompt.
- Actual reasoning-disabled latency, model quality, or output-token counts on the M1 Max.
- Native MLX/Metal execution, actual model downloads, Kokoro voice files, spaCy resource download, and real offline voice inference.
- Real speech recognition accuracy for “Echo, Seattle, and M3 screws.” No actual transcript is reported because no recording was transcribed on the target Mac.
- Safari/Chrome microphone format negotiation on macOS, browser audio permissions, autoplay, or physical first audible latency.
- Live Docker/SearXNG engine availability or a real Seattle-course search through this app. Docker was unavailable in this environment. `scripts/search-start` and `scripts/doctor` perform the real JSON check on the target Mac.
- M1 Max memory pressure/swap and cold/warm inference timings.
- A ten-turn **real-model Mac** conversation with two live searches and voice turns.
- macOS `scripts/stop` process-identity checks and Finder launch behavior; foreground SIGINT shutdown was tested.

**These are remaining acceptance checks, not passed milestones.** The app and setup commands are delivered; the complete hardware integration cannot honestly be certified from a Linux workspace without access to that Mac.

## Observed versions and pins

- Python 3.12.14; Node 24.22.1; npm 11.9.0.
- FastAPI 0.162.2; httpx 0.28.1; Uvicorn 0.54.0; trafilatura 2.3.1.
- Vite 8.3.7; exact React/Markdown/TypeScript/Vitest versions in `frontend/package.json` and lockfile.
- MLX Audio 0.6.5; MLX/Metal 0.32.4; Misaki 0.9.4; soundfile 0.14.0; spaCy 3.8.14. Native pins in the audio requirements/constraints files.
- Speech models: `mlx-community/Qwen3-ASR-0.6B-8bit`, `mlx-community/Kokoro-82M-bf16`. Audio preparation records actual downloaded model revisions on the Mac.
- Ollama model: configurable, default `echo`. No second large model downloaded.
- SearXNG: first explicit setup resolves/pulls official image and records its actual digest; no fictional pretested digest was supplied.

The first broad Misaki English-extra resolution introduced an unnecessary PyTorch/curated-transformer dependency conflict. Final requirements use the actual `trf=False` Kokoro pipeline dependencies and cross-resolve successfully. The cross-check used a locally built pure-Python `docopt==0.6.2` wheel because the source package has no published binary wheel. Native setup can build that pure-Python dependency normally. No PyTorch dependency is required by this app's final speech stack.

## Known practical limits

- Whole-response speech synthesis, not streaming TTS. Text streams independently.
- An active MLX job may complete after Stop; the app discards it, and the single process retains serialization.
- Silence checking uses an energy threshold. Loud background noise may still produce a mistaken transcript; review is the default.
- Conservative estimated context counts may underuse context; they are labeled, with actual Ollama counts exposed in timing details.
- A saved citation means the app retrieved that source. It does not prove the associated claim or all facts on the page.
- Local-only single-user app, with origin/host protections; no remote authentication, concurrent multi-user sessions, or remote access.
- Abandoned audio cleanup is lazy at the next job and at startup; completed playback/cancellation deletes promptly.
- Training redaction detects common credential patterns, not arbitrary personal information. Exports require user review.
- JSON export is available; restoration is currently a stopped-app runtime-folder backup, not a JSON import feature.

## Reproduction

```bash
.venv/bin/pytest -q
npm test --prefix frontend
npm run build --prefix frontend
.venv/bin/python tests/startup_check.py
.venv/bin/python tests/run_browser.py  # requires Playwright/Chromium tooling
```

Run the real-Mac acceptance steps in `README.md` and append actual transcripts, provider outcomes, cold/warm timings and memory measurements to this report after those tests.

## Performance repair validation

- Backend: 88 tests passed, including exact native search message-prefix/schema preservation with a full history, bounded/cancelled slow page reads, batched history trimming and next-turn prompt updates.
- Browser: 26 assertions passed at desktop 1440×1000 and mobile 390×844; zero page errors. Uses deterministic provider fixtures, not the user's Ollama model.
- No Mac speedup, speech quality improvement, cache hit rate, or personality consistency result is claimed from these tests. The speech backend is unchanged. New Timing fields and scripts/performance.py support diagnosis on the target Mac.
- Shorter retrieval deadlines trade slow-page coverage for bounded waiting. The non-native search router still adds a model pass. Historical test descriptions above refer to earlier versions.


## 4096-token Auto budget repair

Validated the user's full supplied personality (including literal backslash separators) with the exact greeting and brewery request at num_ctx=4096, max_tokens=512, no saved preferences, using deterministic model/search fixtures. Both requests reach model generation; the search request retains evidence for synthesis. Added regressions for a similarly sized generic prompt, long Unicode tool-call accounting, and ASCII/non-ASCII estimates. The user's private prompt is not included in the distributed fixtures. No real Mac/model semantic claim is made.


## Search handoff repair

Regression coverage checks ordinary final message layout, no final tool schema, retention of original question and evidence, verbatim personality at the end of the system message, single-search bounds, explicit Reddit domain filtering and missing-Reddit-evidence handling. The previous cache-prefix assertion is intentionally replaced: identical tool-enabled prefixes are no longer the desired behavior. Tests use deterministic providers; they establish request construction and control flow, not the real model's personality, truthfulness or speed.
