import asyncio, io, wave
from pathlib import Path
import pytest
from im.audio import normalize
from im.audio_worker import AudioWorker


async def test_recording_longer_than_60_seconds_is_rejected(tmp_path):
    source = tmp_path / "long.wav"
    with wave.open(str(source), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(b"\x01\x10" * 16000 * 62)
    with pytest.raises(ValueError, match="60 seconds"):
        await normalize(source, tmp_path / "out.wav")


async def test_worker_serializes_and_discards_cancelled_job(monkeypatch):
    # Real process + MLX cannot run here; exercise queue ownership using controlled futures.
    import im.audio_worker as audio

    monkeypatch.setattr(audio.platform, "system", lambda: "Darwin")
    monkeypatch.setattr(audio.platform, "machine", lambda: "arm64")

    class Pool:
        def __init__(self):
            self.pending = []
            self.submitted = []

        def submit(self, *args):
            import concurrent.futures

            f = concurrent.futures.Future()
            self.pending.append(f)
            self.submitted.append(args)
            return f

    worker = AudioWorker()
    pool = Pool()
    worker.pool = pool
    one = asyncio.create_task(worker.run("tts", {"text": "first"}))
    await asyncio.sleep(0)
    two = asyncio.create_task(worker.run("tts", {"text": "second"}))
    await asyncio.sleep(0)
    assert len(pool.submitted) == 1
    one.cancel()
    await asyncio.sleep(0)
    assert len(pool.submitted) == 1
    pool.pending[0].set_result({"seconds": 1})
    with pytest.raises(asyncio.CancelledError):
        await one
    await asyncio.sleep(0)
    assert len(pool.submitted) == 2
    pool.pending[1].set_result({"seconds": 2})
    assert (await two)["seconds"] == 2
