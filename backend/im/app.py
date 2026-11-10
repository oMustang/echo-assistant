import asyncio, contextlib, importlib.util, json, os, platform, re, shutil, time, uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit
import httpx
from fastapi import FastAPI, HTTPException, Request, UploadFile, File
from fastapi.responses import StreamingResponse, FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, ConfigDict
from starlette.middleware.trustedhost import TrustedHostMiddleware
from .config import data_dir, VOICES, OLLAMA, SEARCH
from .db import DB
from .context import build_context, speakable, ContentFilter, redact_training_secrets
from .providers.ollama import Ollama
from .providers.search import Search
from .providers.search_policy import answer_turn
from .audio_worker import AudioWorker
from .audio import normalize


def uid():
    return str(uuid.uuid4())


def valid_id(value):
    try:
        return str(uuid.UUID(value))
    except ValueError:
        raise HTTPException(422, "Invalid ID")


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Text(Strict):
    text: str = Field(min_length=1, max_length=24000)


class Preference(Text):
    enabled: bool = True


class Chat(Text):
    conversation_id: str
    turn_id: str
    search: bool | None = None
    search_mode: Literal["auto", "off", "always"] = "auto"
    query: str = Field(default="", max_length=2000)


class Settings(Strict):
    model: str = Field(default="echo", pattern=r"^[a-zA-Z0-9_./:@-]{1,160}$")
    num_ctx: int = Field(default=8192, ge=2048, le=32768)
    max_tokens: int = Field(default=512, ge=64, le=4096)
    auto_speak: bool = True
    voice: str = "af_heart"
    speed: float = Field(default=1, ge=0.5, le=2)
    auto_send: bool = False
    theme: Literal["dark", "light"] = "dark"
    stt_model: Literal["mlx-community/Qwen3-ASR-0.6B-8bit"] = (
        "mlx-community/Qwen3-ASR-0.6B-8bit"
    )
    tts_model: Literal["mlx-community/Kokoro-82M-bf16"] = (
        "mlx-community/Kokoro-82M-bf16"
    )


class Speech(Strict):
    message_id: str | None = None
    preview: bool = False
    voice: str = "af_heart"
    speed: float = Field(default=1, ge=0.5, le=2)
    turn_id: str


class Curate(Strict):
    corrected: str = Field(min_length=1, max_length=24000)
    included: bool = False


def create_app(root=None, ollama=None, search=None):
    root = Path(root) if root else data_dir()
    db = DB(root)
    from .memory import Memory
    memory = Memory(db)
    temp = root / "temporary"
    temp.mkdir(exist_ok=True, mode=0o700)
    for p in temp.iterdir():
        if p.is_file():
            p.unlink()
    model = ollama or Ollama()
    retrieval = search or Search()
    worker = AudioWorker()
    turns = {}
    jobs = {}
    current = None

    @asynccontextmanager
    async def lifespan(app):
        db.recover_interrupted()
        yield
        for t in list(turns.values()):
            t.cancel()
        for j in list(jobs.values()):
            j["cancelled"] = True
            j["task"].cancel()
        worker.close()
        for p in temp.iterdir():
            if p.is_file():
                p.unlink(missing_ok=True)

    app = FastAPI(
        title="Inner Monologue", lifespan=lifespan, docs_url=None, redoc_url=None
    )
    app.state.db = db
    app.state.turns = turns
    app.state.jobs = jobs
    app.add_middleware(
        TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"]
    )

    @app.get("/api/memory")
    async def list_memory():
        return db.rows("SELECT * FROM saved_memories ORDER BY created DESC")

    @app.delete("/api/memory/{memory_id}")
    async def delete_memory(memory_id: str):
        if current:
            raise HTTPException(409, "Stop the current reply before deleting memory.")
        record = db.one("SELECT source_message_id FROM saved_memories WHERE id=?", (memory_id,))
        if record:
            db.run("INSERT OR IGNORE INTO revoked_recall VALUES(?)", (record["source_message_id"],))
        db.run("DELETE FROM saved_memories WHERE id=?", (memory_id,))
        # Revoke derived packets too, so deleted recall cannot return via cache.
        db.run("DELETE FROM message_context")
        memory.export()
        return {"ok": True}

    @app.middleware("http")
    async def local_only(request, call_next):
        origin = request.headers.get("origin")
        if origin and origin not in (
            "http://127.0.0.1:8765",
            "http://localhost:8765",
            "http://127.0.0.1:5173",
            "http://localhost:5173",
        ):
            return JSONResponse(
                {"detail": "Cross-origin access blocked"}, status_code=403
            )
        if request.headers.get("sec-fetch-site") == "cross-site":
            return JSONResponse(
                {"detail": "Cross-site access blocked"}, status_code=403
            )
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Cache-Control"] = "no-store"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; connect-src 'self'; img-src 'self' data:; media-src 'self' blob:; object-src 'none'; frame-ancestors 'none'; base-uri 'self'"
        )
        return response

    async def ensure_prompt():
        settings = db.settings()
        saved = db.prompt()
        if saved and saved["model"] == settings["model"]:
            return saved["text"]
        try:
            info = await model.inspect(settings["model"])
        except Exception as e:
            raise HTTPException(
                503,
                "Cannot reach the selected Ollama model. Start Ollama and check that echo exists; no LLM will be downloaded.",
            ) from e
        prompt = info.get("system", "").strip()
        if not prompt:
            raise HTTPException(
                409,
                "No saved system prompt found. Paste your finished Echo prompt in Settings before chatting.",
            )
        db.run(
            "INSERT INTO prompt_versions(text,model) VALUES(?,?)",
            (prompt, settings["model"]),
        )
        return prompt

    @app.get("/api/health")
    async def health():
        async def ollama_health():
            try:
                info = await model.inspect(db.settings()["model"])
                return {
                    "state": "ready",
                    "model": db.settings()["model"],
                    "capabilities": info.get("capabilities", []),
                }
            except Exception:
                return {
                    "state": "unavailable",
                    "detail": "Start Ollama and verify the selected model is installed.",
                }

        async def search_health():
            try:
                async with httpx.AsyncClient(trust_env=False, timeout=3) as c:
                    r = await c.get(SEARCH + "/config")
                    r.raise_for_status()
                    return {
                        "state": "available",
                        "detail": "Service reachable; use scripts/doctor for an actual JSON search check.",
                    }
            except Exception:
                return {
                    "state": "unavailable",
                    "detail": "Start Docker Desktop, then scripts/search-start.",
                }

        oh, sh = await asyncio.gather(ollama_health(), search_health())
        native = platform.system() == "Darwin" and platform.machine() == "arm64"
        installed = importlib.util.find_spec("mlx_audio") is not None
        return {
            "app": "ready",
            "ollama": oh,
            "search": sh,
            "audio": {
                "state": (
                    "prepared"
                    if native and installed and (root / "audio-prepared.json").exists()
                    else "setup needed"
                ),
                "native": native,
                "installed": installed,
                "ffmpeg": bool(shutil.which("ffmpeg")),
                "last_error": worker.last_error,
            },
            "prompt_ready": bool(db.prompt()),
            "voices": VOICES,
        }

    @app.get("/api/settings")
    async def settings():
        return db.settings()

    @app.put("/api/settings")
    async def update_settings(value: Settings):
        if value.voice not in VOICES:
            raise HTTPException(422, "Unsupported voice")
        if value.max_tokens + 1024 >= value.num_ctx:
            raise HTTPException(422, "Context must leave room for input and output")
        if value.model != db.settings()["model"]:
            if turns:
                raise HTTPException(
                    409, "Stop the current turn before switching models"
                )
            try:
                await model.inspect(value.model)
            except Exception:
                raise HTTPException(422, "That model is not installed in Ollama")
        db.save_settings(value.model_dump())
        return db.settings()

    @app.get("/api/prompt")
    async def prompt():
        try:
            await ensure_prompt()
        except HTTPException:
            pass
        return {
            "current": db.prompt(),
            "versions": db.rows(
                "SELECT id,model,created FROM prompt_versions ORDER BY id DESC"
            ),
        }

    @app.get("/api/prompt/{version}")
    async def prompt_version(version: int):
        row = db.one("SELECT * FROM prompt_versions WHERE id=?", (version,))
        if not row:
            raise HTTPException(404, "Prompt version not found")
        return row

    @app.put("/api/prompt")
    async def save_prompt(value: Text):
        saved = db.prompt()
        if (
            not saved
            or saved["text"] != value.text
            or saved["model"] != db.settings()["model"]
        ):
            db.run(
                "INSERT INTO prompt_versions(text,model) VALUES(?,?)",
                (value.text, db.settings()["model"]),
            )
        return db.prompt()

    @app.get("/api/preferences")
    async def preferences():
        return db.rows("SELECT * FROM preferences ORDER BY created,rowid")

    @app.post("/api/preferences")
    async def add_preference(value: Preference):
        id = uid()
        db.run(
            "INSERT INTO preferences(id,text,enabled) VALUES(?,?,?)",
            (id, value.text, value.enabled),
        )
        return {"id": id}

    @app.put("/api/preferences/{id}")
    async def edit_preference(id: str, value: Preference):
        if not db.one("SELECT id FROM preferences WHERE id=?", (id,)):
            raise HTTPException(404, "Preference not found")
        db.run(
            "UPDATE preferences SET text=?,enabled=?,updated=CURRENT_TIMESTAMP WHERE id=?",
            (value.text, value.enabled, id),
        )
        return {"ok": True}

    @app.delete("/api/preferences/{id}")
    async def delete_preference(id: str):
        db.run("DELETE FROM preferences WHERE id=?", (id,))
        return {"ok": True}

    @app.get("/api/conversations")
    async def conversations():
        return db.rows("SELECT * FROM conversations ORDER BY rowid DESC")

    @app.post("/api/conversations")
    async def new_conversation():
        id = uid()
        db.run(
            "INSERT INTO conversations(id,title) VALUES(?,'New conversation')", (id,)
        )
        return {"id": id, "title": "New conversation"}

    @app.get("/api/conversations/{id}")
    async def conversation(id: str):
        row = db.one("SELECT * FROM conversations WHERE id=?", (id,))
        if not row:
            raise HTTPException(404, "Conversation not found")
        return row | {"messages": db.messages(id)}

    def remove_audio(job):
        job["cancelled"] = True
        job["task"].cancel()
        job["path"].unlink(missing_ok=True)

    @app.delete("/api/conversations/{id}")
    async def delete_conversation(id: str):
        active = [
            m["turn_id"]
            for m in db.rows(
                "SELECT turn_id FROM messages WHERE conversation_id=?", (id,)
            )
        ]
        for tid in active:
            if tid in turns:
                turns[tid].cancel()
        if active:
            await asyncio.gather(
                *(turns[t] for t in active if t in turns), return_exceptions=True
            )
        for j in jobs.values():
            if j.get("conversation_id") == id:
                remove_audio(j)
        db.run("DELETE FROM conversations WHERE id=?", (id,))
        db.run("DELETE FROM message_context")
        memory.export()
        return {"ok": True}

    @app.post("/api/turns/{id}/cancel")
    async def cancel(id: str):
        if id in turns:
            turns[id].cancel()
        for j in jobs.values():
            if j["turn_id"] == id:
                remove_audio(j)
        return {"ok": True}

    @app.post("/api/chat")
    async def chat(value: Chat, request: Request):
        nonlocal current
        valid_id(value.turn_id)
        if not db.one(
            "SELECT id FROM conversations WHERE id=?", (value.conversation_id,)
        ):
            raise HTTPException(404, "Conversation not found")
        existing = db.one(
            "SELECT * FROM messages WHERE turn_id=? AND role='user'", (value.turn_id,)
        )
        if existing:
            raise HTTPException(
                409,
                "This turn already exists. Reopen the conversation to see its result; it will not be submitted twice.",
            )
        if current:
            raise HTTPException(409, "Another turn is running. Stop it first.")
        current = value.turn_id
        turns[value.turn_id] = asyncio.current_task()
        try:
            prompt = await ensure_prompt()
        except asyncio.CancelledError:
            current = None
            turns.pop(value.turn_id, None)
            raise HTTPException(409, "Turn cancelled before generation")
        except BaseException:
            current = None
            turns.pop(value.turn_id, None)
            raise
        settings = db.settings()
        history = db.messages(value.conversation_id)
        prefs = db.rows("SELECT * FROM preferences")
        assistant = uid()
        user = uid()
        with db.connect() as c:
            c.execute(
                "INSERT INTO messages VALUES(?,?,?,?,?,?,CURRENT_TIMESTAMP)",
                (
                    user,
                    value.conversation_id,
                    "user",
                    value.text,
                    "complete",
                    value.turn_id,
                ),
            )
            c.execute(
                "INSERT INTO messages VALUES(?,?,?,?,?,?,CURRENT_TIMESTAMP)",
                (
                    assistant,
                    value.conversation_id,
                    "assistant",
                    "",
                    "generating",
                    value.turn_id,
                ),
            )
            c.execute(
                "UPDATE conversations SET title=? WHERE id=? AND title='New conversation'",
                (value.text[:65], value.conversation_id),
            )
        memory_started = time.perf_counter()
        saved_id = memory.save_explicit(value.text, user)
        memories = memory.retrieve(value.text, value.conversation_id, [user] + [m["id"] for m in history[-8:]])
        if saved_id:
            memories.insert(0, {"id": saved_id, "text": "User explicitly saved this statement: " + value.text})
        memory_seconds = time.perf_counter() - memory_started
        queue = asyncio.Queue()
        started = time.perf_counter()
        result = ""
        status = "failed"
        terminal = False
        timings = {"local_memory_seconds": memory_seconds}

        async def event(kind, **data):
            await queue.put({"event": kind, "data": {"turn_id": value.turn_id, **data}})

        async def produce():
            nonlocal result, status, current, terminal
            try:
                await event(
                    "status",
                    state="searching" if value.search else "generating",
                    message_id=assistant,
                )
                sources = []
                mode = (
                    ("always" if value.search else "off")
                    if value.search is not None
                    else value.search_mode
                )
                filtered = ContentFilter()
                reasoning = False
                final = None
                last_save = time.perf_counter()
                budget = {}
                async for chunk in answer_turn(
                    model,
                    retrieval,
                    prompt,
                    prefs,
                    history,
                    value.text,
                    settings,
                    mode,
                    value.query,
                    memories=memories,
                ):
                    if "_packet" in chunk:
                        db.run("INSERT OR REPLACE INTO message_context VALUES(?,?)", (user, chunk["_packet"]))
                        continue
                    if "_replace" in chunk:
                        result = ""
                        filtered = ContentFilter()
                        final = None
                        await event("text_replace", text="")
                        db.run("UPDATE messages SET text=? WHERE id=?", ("", assistant))
                        continue
                    if "_warning" in chunk:
                        await event(
                            "status", state="generating", warning=chunk["_warning"]
                        )
                        continue
                    if "_status" in chunk:
                        data = chunk["_status"]
                        if "context" in data:
                            budget = data["context"]
                        for key in (
                            "route_seconds",
                            "search_seconds",
                            "discovery_seconds",
                            "page_seconds",
                        ):
                            if data.get(key) is not None:
                                timings[key] = data[key]
                        await event("status", **data)
                        continue
                    if "_sources" in chunk:
                        sources = chunk["_sources"]
                        with db.connect() as c:
                            c.execute(
                                "DELETE FROM sources WHERE message_id=?", (assistant,)
                            )
                            for s in sources:
                                c.execute(
                                    "INSERT INTO sources(turn_id,message_id,number,url,title,excerpt,snippet_only,retrieved) VALUES(?,?,?,?,?,?,?,?)",
                                    (
                                        value.turn_id,
                                        assistant,
                                        s["number"],
                                        s["url"],
                                        s["title"],
                                        s["excerpt"],
                                        s["snippet_only"],
                                        s["retrieved"],
                                    ),
                                )
                        await event("sources", sources=sources)
                        continue
                    msg = chunk.get("message", {})
                    if msg.get("thinking"):
                        reasoning = True
                    previous_reset = filtered.reset_count
                    delta = filtered.feed(msg.get("content", ""))
                    if filtered.reset_count != previous_reset:
                        result = ""
                        await event("text_replace", text="")
                        db.run(
                            "UPDATE messages SET text=? WHERE id=?", (result, assistant)
                        )
                    if delta:
                        if not result:
                            timings["first_text_seconds"] = (
                                time.perf_counter() - started
                            )
                        result += delta
                        await event("text_delta", text=delta)
                        if time.perf_counter() - last_save > 0.5:
                            db.run(
                                "UPDATE messages SET text=? WHERE id=?",
                                (result, assistant),
                            )
                            last_save = time.perf_counter()
                    if chunk.get("done"):
                        final = chunk
                previous_reset = filtered.reset_count
                extra = filtered.feed("", final=True)
                if filtered.reset_count != previous_reset:
                    result = ""
                    await event("text_replace", text="")
                if extra:
                    result += extra
                    await event("text_delta", text=extra)
                if reasoning or filtered.detected:
                    await event(
                        "status",
                        state="generating",
                        warning="The model returned thinking output or thinking markers despite think:false. IM filtered it; a provisional prefix may have appeared before its closing marker arrived. Check the Ollama model/template if this continues.",
                    )
                if final is None:
                    raise ValueError(
                        "Ollama closed the stream without a completion record. The reply is incomplete."
                    )
                if not result.strip():
                    raise ValueError(
                        "Ollama returned no answer content. Check model thinking compatibility."
                    )
                status = (
                    "truncated" if final.get("done_reason") == "length" else "complete"
                )
                timings.update(
                    total_seconds=time.perf_counter() - started,
                    prompt_eval_count=final.get("prompt_eval_count"),
                    prompt_eval_cached_count=final.get("prompt_eval_cached_count"),
                    eval_count=final.get("eval_count"),
                    model_load_seconds=final["load_duration"] / 1e9 if final.get("load_duration") is not None else None,
                    prompt_processing_seconds=final["prompt_eval_duration"] / 1e9 if final.get("prompt_eval_duration") is not None else None,
                    answer_generation_seconds=final["eval_duration"] / 1e9 if final.get("eval_duration") is not None else None,
                )
                await event(
                    "done",
                    message_id=assistant,
                    status=status,
                    timings=timings,
                    context=budget,
                )
                terminal = True
            except asyncio.CancelledError:
                status = "interrupted"
                await event(
                    "done",
                    message_id=assistant,
                    status=status,
                    timings={"total_seconds": time.perf_counter() - started},
                )
                terminal = True
            except Exception as e:
                status = "failed"
                detail = (
                    str(e)
                    if isinstance(e, (ValueError, RuntimeError))
                    else "A local provider failed. Check component health and scripts/doctor, then retry."
                )
                await event("error", message=detail, message_id=assistant)
                terminal = True
            finally:
                db.run(
                    "UPDATE messages SET text=?,status=? WHERE id=?",
                    (result, status, assistant),
                )
                turns.pop(value.turn_id, None)
                if current == value.turn_id:
                    current = None
                await queue.put(None)

        task = asyncio.create_task(produce())
        turns[value.turn_id] = task
        await asyncio.sleep(
            0
        )  # Enter producer's try/finally before it can be cancelled.

        async def stream():
            try:
                while True:
                    try:
                        item = await asyncio.wait_for(queue.get(), 10)
                    except asyncio.TimeoutError:
                        yield ": keepalive\n\n"
                        continue
                    if item is None:
                        break
                    yield "event: " + item["event"] + "\ndata: " + json.dumps(
                        item["data"]
                    ) + "\n\n"
            finally:
                if not task.done():
                    task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await task

        return StreamingResponse(
            stream(),
            media_type="text/event-stream",
            headers={"X-Accel-Buffering": "no"},
        )

    @app.post("/api/transcribe")
    async def transcribe(turn_id: str, file: UploadFile = File(...)):
        valid_id(turn_id)
        raw = temp / (uid() + ".recording")
        wav = raw.with_suffix(".wav")
        started = time.perf_counter()
        # Share cancellation registry with chat and synthesis.
        task = asyncio.current_task()
        if turn_id in turns:
            raise HTTPException(409, "Turn ID already active")
        turns[turn_id] = task
        try:
            total = 0
            with raw.open("wb") as f:
                while chunk := await file.read(65536):
                    total += len(chunk)
                    if total > 20 * 1024 * 1024:
                        raise HTTPException(413, "Recording exceeds 20MB")
                    f.write(chunk)
            if not total:
                raise HTTPException(422, "Empty recording")
            duration = await normalize(raw, wav)
            answer = await worker.run(
                "stt", {"model": db.settings()["stt_model"], "path": str(wav)}
            )
            if not answer["text"]:
                raise HTTPException(422, "No speech recognized. Please try again.")
            return answer | {
                "duration": duration,
                "total_seconds": time.perf_counter() - started,
                "warnings": ["Review the transcript before sending."],
            }
        except (ValueError, RuntimeError, ImportError) as e:
            raise HTTPException(422, str(e))
        except asyncio.CancelledError:
            raise HTTPException(409, "Transcription cancelled")
        finally:
            turns.pop(turn_id, None)
            raw.unlink(missing_ok=True)
            wav.unlink(missing_ok=True)
            await file.close()

    @app.post("/api/speech")
    async def speech(value: Speech):
        valid_id(value.turn_id)
        if value.voice not in VOICES:
            raise HTTPException(422, "Unsupported voice")
        # Avoid stale, unbounded jobs and retain at most 32 short-lived results.
        now = time.monotonic()
        for jid, j in list(jobs.items()):
            if now - j["created"] > 600 or (len(jobs) >= 32 and j["task"].done()):
                remove_audio(j)
                jobs.pop(jid)
        if sum(not j["task"].done() and not j["cancelled"] for j in jobs.values()) >= 3:
            raise HTTPException(
                429, "Audio queue is full. Stop playback before trying again."
            )
        cid = None
        if value.preview:
            text = "hey, i’m Echo. ready when you are."
        else:
            row = db.one(
                "SELECT * FROM messages WHERE id=? AND role='assistant' AND status='complete'",
                (value.message_id,),
            )
            if not row:
                raise HTTPException(
                    422, "Only completed assistant replies can be spoken"
                )
            text = speakable(row["text"])
            cid = row["conversation_id"]
        if not text:
            raise HTTPException(422, "This message has no speakable text")
        id = uid()
        path = temp / (id + ".wav")
        job = {
            "status": "queued",
            "path": path,
            "cancelled": False,
            "turn_id": value.turn_id,
            "conversation_id": cid,
            "created": now,
        }

        async def synthesize():
            try:
                job["status"] = "synthesizing"
                result = await worker.run(
                    "tts",
                    {
                        "model": db.settings()["tts_model"],
                        "text": text,
                        "voice": value.voice,
                        "speed": value.speed,
                        "path": str(path),
                    },
                )
                if job["cancelled"]:
                    path.unlink(missing_ok=True)
                    return
                job.update(result, status="ready")
            except asyncio.CancelledError:
                job["status"] = "cancelled"
                path.unlink(missing_ok=True)
            except Exception as e:
                job.update(status="failed", error=str(e))
                path.unlink(missing_ok=True)

        job["task"] = asyncio.create_task(synthesize())
        jobs[id] = job
        return {"id": id, "status": "queued"}

    @app.get("/api/audio/{id}/status")
    async def audio_status(id: str):
        j = jobs.get(id)
        if not j:
            raise HTTPException(404, "Audio expired; replay to regenerate")
        return {
            k: v
            for k, v in j.items()
            if k in ("status", "error", "seconds", "cold", "sample_rate", "cancelled")
        }

    @app.get("/api/audio/{id}")
    async def audio(id: str):
        j = jobs.get(id)
        if not j or j["cancelled"] or j["status"] != "ready" or not j["path"].is_file():
            raise HTTPException(404, "Audio is not ready or expired")
        return FileResponse(j["path"], media_type="audio/wav")

    @app.delete("/api/audio/{id}")
    async def clear_audio(id: str):
        if id in jobs:
            remove_audio(jobs[id])
        return {"ok": True}

    @app.put("/api/messages/{id}/example")
    async def example(id: str, value: Curate):
        m = db.one("SELECT * FROM messages WHERE id=? AND role='assistant'", (id,))
        if not m:
            raise HTTPException(404, "Message not found")
        # Explicit selection only; keep just user/assistant text, not prompts or retrieved pages.
        context = []
        for x in db.messages(m["conversation_id"]):
            if x["id"] == id:
                break
            context.append({"role": x["role"], "text": x["text"]})
        existing = db.one("SELECT id FROM curated_examples WHERE message_id=?", (id,))
        eid = existing["id"] if existing else uid()
        db.run(
            "INSERT OR REPLACE INTO curated_examples(id,message_id,original,corrected,context,included) VALUES(?,?,?,?,?,?)",
            (eid, id, m["text"], value.corrected, json.dumps(context), value.included),
        )
        return {"id": eid}

    @app.get("/api/examples")
    async def examples():
        return db.rows(
            "SELECT id,message_id,original,corrected,included,created FROM curated_examples ORDER BY rowid DESC"
        )

    @app.delete("/api/examples/{id}")
    async def delete_example(id: str):
        db.run("DELETE FROM curated_examples WHERE id=?", (id,))
        return {"ok": True}

    @app.get("/api/export/examples")
    async def export_examples():
        rows = db.rows(
            "SELECT original,corrected,context FROM curated_examples WHERE included=1"
        )
        return Response(
            "\n".join(
                json.dumps(
                    redact_training_secrets(
                        {
                            "original": x["original"],
                            "corrected": x["corrected"],
                            "context": json.loads(x["context"]),
                        }
                    )
                )
                for x in rows
            ),
            media_type="application/x-ndjson",
            headers={
                "Content-Disposition": 'attachment; filename="echo-reviewed-examples.jsonl"'
            },
        )

    @app.get("/api/export/{format}")
    async def export(format: Literal["json", "md"]):
        conversations = [
            x | {"messages": db.messages(x["id"])}
            for x in db.rows("SELECT * FROM conversations ORDER BY rowid")
        ]
        if format == "json":
            content = json.dumps(
                {
                    "schema_version": 1,
                    "conversations": conversations,
                    "settings": db.settings(),
                    "preferences": db.rows("SELECT * FROM preferences"),
                    "prompt_versions": db.rows("SELECT * FROM prompt_versions"),
                },
                indent=2,
            )
            mime = "application/json"
        else:
            content = "\n\n".join(
                "# "
                + c["title"]
                + "\n\n"
                + "\n\n".join(
                    "## "
                    + m["role"]
                    + " ("
                    + m["status"]
                    + ")\n\n"
                    + m["text"]
                    + (
                        "\n\nSources:\n"
                        + "\n".join(
                            f"[{s['number']}] {s['title']} — {s['url']}"
                            for s in m["sources"]
                        )
                        if m["sources"]
                        else ""
                    )
                    for m in c["messages"]
                )
                for c in conversations
            )
            mime = "text/markdown"
        return Response(
            content,
            media_type=mime,
            headers={
                "Content-Disposition": f'attachment; filename="inner-monologue.{format}"'
            },
        )

    dist = Path(__file__).resolve().parents[2] / "frontend/dist"
    if dist.is_dir():
        app.mount("/", StaticFiles(directory=dist, html=True), name="frontend")
    return app
