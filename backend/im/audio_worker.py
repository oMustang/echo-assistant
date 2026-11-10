"""One spawned inference process; models stay warm, jobs execute serially."""

import asyncio, concurrent.futures, multiprocessing, os, platform, time
from pathlib import Path

_models = {}


def infer(kind, payload):
    # Normal use cannot silently download models. Preparation is a deliberate command.
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
    started = time.perf_counter()
    model_id = payload["model"]
    cold = model_id not in _models
    if cold:
        if kind == "stt":
            from mlx_audio.stt import load
        else:
            from mlx_audio.tts.utils import load_model as load
        _models[model_id] = load(model_id)
    model = _models[model_id]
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
    for result in model.generate(
        text=payload["text"],
        voice=payload["voice"],
        speed=payload["speed"],
        lang_code="b" if payload["voice"].startswith("b") else "a",
    ):
        parts.append(np.asarray(result.audio.astype(mx.float32)))
        rate = result.sample_rate
    if not parts or rate is None:
        raise RuntimeError("Voice model returned no audio")
    sf.write(payload["path"], np.concatenate(parts), rate, subtype="PCM_16")
    return {"sample_rate": rate, "seconds": time.perf_counter() - started, "cold": cold}


class AudioWorker:
    def __init__(self):
        self.pool = None
        self.lock = asyncio.Lock()
        self.last_error = None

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
