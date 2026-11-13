"""One spawned inference process; models stay warm, jobs execute serially."""

import asyncio, concurrent.futures, multiprocessing, os, platform, time, json
from pathlib import Path

_models = {}
_sessions = {}


def infer(kind, payload):
    # Normal use cannot silently download models. Preparation is a deliberate command.
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
    started = time.perf_counter()
    model_id = payload["model"]
    cold = model_id not in _models
    if cold:
        if not kind.startswith("stt"):
            _models.clear()  # Only one TTS model may remain resident in its dedicated lane.
        if kind.startswith("stt"):
            from mlx_audio.stt import load
        else:
            from mlx_audio.tts.utils import load_model as load
        from .voice import REVISIONS
        if model_id in REVISIONS:
            from huggingface_hub import snapshot_download
            local = snapshot_download(model_id, revision=REVISIONS[model_id], local_files_only=True,
                                      allow_patterns=['*.json','*.safetensors','*.txt','*.model','*.tiktoken'])
        else:
            local = model_id
        _models[model_id] = load(local)
    model = _models[model_id]
    if kind.startswith('stt_'):
        import numpy as np
        if kind == 'stt_warm':
            return dict(text='', cold=cold, seconds=time.perf_counter()-started)
        sid = payload['session']
        if kind == 'stt_start':
            # One live utterance per ASR lane; previous caches cannot accumulate.
            _sessions.clear()
            _sessions[sid] = model.create_streaming_session(language='en-US')
            return dict(text='', cold=cold, seconds=time.perf_counter()-started)
        session = _sessions.get(sid)
        if session is None:
            raise ValueError('Speech session expired')
        if kind == 'stt_cancel':
            session.cancel(); _sessions.pop(sid, None)
            return dict(text='')
        if kind == 'stt_feed':
            session.feed(np.frombuffer(payload['pcm'], dtype='<f4'))
            text = ''.join(session.step(max_decode_tokens=32))
        else:
            session.close()
            parts = []
            while not session.done:
                parts.extend(session.step(max_decode_tokens=32))
            text = ''.join(parts)
            _sessions.pop(sid, None)
        return dict(text=text, cold=cold, seconds=time.perf_counter()-started)
    if kind == "stt":
        result = model.generate(payload["path"], language="English")
        return {
            "text": result.text.strip(),
            "seconds": time.perf_counter() - started,
            "cold": cold,
        }
    import numpy as np
    import mlx.core as mx
    import soundfile as sf

    parts = []
    rate = None
    cancel_path = Path(payload['path']).with_suffix('.cancel')
    if cancel_path.exists(): raise InterruptedError('Speech interrupted')
    from .voice import QWEN_MODELS, QWEN_DESIGN, QWEN_FIXED, fixed_reference, DESIGNED_VOICES, DELIVERY, speech_token_budget
    options = dict(text=payload['text'], voice=payload['voice'], speed=payload['speed'])
    if model_id in QWEN_MODELS:
        identity = DESIGNED_VOICES[payload['voice']]+' ' if model_id == QWEN_DESIGN else ''
        options.update(lang_code='English', instruct=identity+DELIVERY.get(payload.get('delivery'), DELIVERY['neutral'])+
                       ' Say only the supplied words. Stop when the sentence ends; do not continue into another utterance.',
                       stream=True, streaming_interval=.24,
                       max_tokens=speech_token_budget(payload['text'],payload.get('delivery')), verbose=False)
    else:
        options['lang_code'] = 'b' if payload['voice'].startswith('b') else 'a'
    if model_id == QWEN_FIXED:
        # Base reference synthesis ignores instructions. Keep one saved speaker;
        # never pass a description that could create a fresh identity.
        options.pop('voice', None)
        options.pop('instruct', None)
        options.update(fixed_reference(payload['voice']))
    pcm_path = Path(payload.get('pcm_path', payload['path']+'.pcm'))
    metadata = pcm_path.with_suffix('.json')
    first_audio = None
    speech_tokens = 0
    with pcm_path.open('wb') as pcm:
        for result in model.generate(**options):
            if cancel_path.exists(): raise InterruptedError('Speech interrupted')
            samples = np.asarray(result.audio.astype(mx.float32)).reshape(-1)
            if not samples.size:
                continue
            speech_tokens += getattr(result,'token_count',0) or 0
            parts.append(samples)
            rate = result.sample_rate
            pcm.write((np.clip(samples, -1, 1)*32767).astype('<i2').tobytes()); pcm.flush()
            if first_audio is None:
                first_audio = time.perf_counter()-started
                staging = metadata.with_suffix('.new')
                staging.write_text(json.dumps(dict(sample_rate=rate, first_audio_seconds=first_audio)))
                staging.replace(metadata)
    if not parts or rate is None:
        raise RuntimeError("Voice model returned no audio")
    sf.write(payload["path"], np.concatenate(parts), rate, subtype="PCM_16")
    return {"sample_rate": rate, "seconds": time.perf_counter() - started, "cold": cold,
            'first_audio_seconds':first_audio, 'audio_seconds':sum(len(p) for p in parts)/rate,
            'speech_tokens':speech_tokens,'token_budget':options.get('max_tokens'),
            'hit_token_budget':bool(options.get('max_tokens') and speech_tokens>=options['max_tokens'])}


class AudioWorker:
    def __init__(self, interruptible=False):
        self.pool = None
        self.lock = asyncio.Lock()
        self.last_error = None
        self.interruptible = interruptible

    async def run(self, kind, payload):
        if platform.system() != "Darwin" or platform.machine() != "arm64":
            raise RuntimeError(
                "Local speech requires an Apple Silicon Mac. Typed chat still works."
            )
        async with self.lock:
            if self.pool is None:
                self.pool = concurrent.futures.ProcessPoolExecutor(
                    max_workers=1, mp_context=multiprocessing.get_context("spawn")
                )
            future = asyncio.wrap_future(self.pool.submit(infer, kind, payload))
            try:
                # Shield ensures cancelled requests do not release serialization before inference exits.
                return await asyncio.shield(future)
            except asyncio.CancelledError:
                if self.interruptible:
                    # Stop at the next waveform boundary and preserve warm weights.
                    marker = Path(payload['path']).with_suffix('.cancel')
                    marker.touch()
                    try:
                        await asyncio.wait_for(asyncio.shield(future), 1.5)
                    except asyncio.TimeoutError:
                        # A stalled/cold backend cannot monopolize the lane indefinitely.
                        self.close(); self.pool = None
                        future.add_done_callback(lambda f: f.exception() if not f.cancelled() else None)
                    except Exception:
                        pass
                    finally:
                        marker.unlink(missing_ok=True)
                        for p in (Path(payload['path']),Path(payload.get('pcm_path',payload['path']+'.pcm'))):
                            p.unlink(missing_ok=True)
                    raise
                try:
                    await asyncio.shield(future)
                except Exception:
                    pass
                raise
            except Exception as e:
                self.last_error = str(e)
                raise

    def close(self):
        if self.pool:
            for p in list((self.pool._processes or {}).values()):
                p.terminate()
            self.pool.shutdown(wait=False, cancel_futures=True)


class SpeechWorkers:
    """Independent warm ASR/TTS lanes; a cancelled voice cannot block new dictation."""
    def __init__(self):
        self.stt = AudioWorker()
        self.tts = AudioWorker(interruptible=True)

    @property
    def last_error(self):
        return self.stt.last_error or self.tts.last_error

    async def run(self, kind, payload):
        return await (self.stt if kind.startswith('stt') else self.tts).run(kind, payload)

    def close(self):
        self.stt.close(); self.tts.close()
