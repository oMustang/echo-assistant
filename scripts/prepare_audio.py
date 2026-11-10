import json, os, platform, sys, tempfile, time
from pathlib import Path
from im.config import data_dir, DEFAULTS, VOICES


def main():
    if platform.system() != "Darwin" or platform.machine() != "arm64":
        sys.exit(
            "Audio preparation must run natively on Apple Silicon, not Linux/Docker/Rosetta."
        )
    if not __import__("shutil").which("ffmpeg"):
        sys.exit("Install ffmpeg first: brew install ffmpeg espeak-ng")
    from huggingface_hub import snapshot_download

    # Downloads are explicit and progress is shown by Hugging Face.
    revisions = {}
    for name in ("stt_model", "tts_model"):
        repo = DEFAULTS[name]
        print("Preparing", repo, flush=True)
        path = Path(snapshot_download(repo))
        revisions[repo] = path.name
    # Misaki's spaCy English model is a separate dependency; prepare it while online.
    import spacy

    if not spacy.util.is_package("en_core_web_sm"):
        from spacy.cli import download

        download("en_core_web_sm")
    # Initialize both language pipelines, pronunciation dictionaries, and every offered voice.
    from mlx_audio.tts.utils import load_model

    model = load_model(DEFAULTS["tts_model"])
    for lang in ("a", "b"):
        pipeline = model._get_pipeline(lang)
        for voice in VOICES:
            if voice.startswith(lang):
                pipeline.load_voice(voice)
    for result in model.generate(
        text="Echo, Seattle, and M3 screws.", voice="af_heart", speed=1, lang_code="a"
    ):
        pass
    print("Kokoro synthesis smoke passed; sample rate:", result.sample_rate)
    # Test the same offline adapters used by the app, including ASR loading.
    from im.audio_worker import infer

    with tempfile.TemporaryDirectory() as tmp:
        wav = str(Path(tmp) / "check.wav")
        print(
            "Offline TTS:",
            infer(
                "tts",
                {
                    "model": DEFAULTS["tts_model"],
                    "path": wav,
                    "text": "Echo, Seattle, and M3 screws.",
                    "voice": "af_heart",
                    "speed": 1,
                },
            ),
        )
        asr = infer("stt", {"model": DEFAULTS["stt_model"], "path": wav})
        print("Synthetic ASR transcript:", asr)
        if not asr["text"]:
            sys.exit("ASR returned no text. Audio preparation did not pass.")
    root = data_dir()
    root.mkdir(parents=True, exist_ok=True)
    (root / "audio-prepared.json").write_text(
        json.dumps(
            {
                "models": revisions,
                "prepared": time.time(),
                "synthetic_asr": asr["text"],
            },
            indent=2,
        )
    )
    print(
        "Prepared. Next test a real microphone sentence; synthetic ASR is not a microphone check."
    )


if __name__ == "__main__":
    main()
