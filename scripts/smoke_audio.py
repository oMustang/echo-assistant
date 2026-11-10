import asyncio, json, sys, tempfile
from pathlib import Path
from im.audio_worker import AudioWorker
from im.audio import normalize
from im.config import DEFAULTS


async def main():
    if len(sys.argv) != 2:
        sys.exit(
            "Usage: ./scripts/smoke-audio recording.wav (say: Echo, Seattle, and M3 screws)"
        )
    worker = AudioWorker()
    try:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "input.wav"
            await normalize(Path(sys.argv[1]).resolve(), path)
            for attempt in ("cold", "warm"):
                print(
                    attempt,
                    json.dumps(
                        await worker.run(
                            "stt", {"model": DEFAULTS["stt_model"], "path": str(path)}
                        )
                    ),
                )
            for attempt in ("cold", "warm"):
                print(
                    attempt,
                    json.dumps(
                        await worker.run(
                            "tts",
                            {
                                "model": DEFAULTS["tts_model"],
                                "path": str(Path(tmp) / "out.wav"),
                                "text": "Echo, Seattle, and M3 screws.",
                                "voice": "af_heart",
                                "speed": 1,
                            },
                        )
                    ),
                )
    finally:
        worker.close()


if __name__ == "__main__":
    asyncio.run(main())
