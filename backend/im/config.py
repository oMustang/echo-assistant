from pathlib import Path
import os, platform

DEFAULTS = dict(
    # Temporary migration selection; promotion explicitly persists llamacpp.
    runtime="ollama",
    model="echo",
    recall_mode="recent",
    search_context_policy="legacy",
    search_evidence_budget=900,
    num_ctx=4096,
    max_tokens=512,
    auto_speak=True,
    voice="af_heart",
    speed=1.0,
    auto_send=False,
    theme="dark",
    stt_model="mlx-community/Qwen3-ASR-0.6B-8bit",
    tts_model="mlx-community/Kokoro-82M-bf16",
)
VOICES = [
    "af_heart",
    "af_bella",
    "af_nicole",
    "af_sarah",
    "af_sky",
    "am_adam",
    "am_michael",
    "bf_emma",
    "bf_isabella",
    "bm_george",
    "bm_lewis",
]


def data_dir():
    default = Path.home() / (
        "Library/Application Support/InnerMonologue"
        if platform.system() == "Darwin"
        else ".local/share/inner-monologue"
    )
    return Path(os.environ.get("IM_DATA_DIR", default)).expanduser().resolve()


OLLAMA = "http://127.0.0.1:11434"
LLAMACPP = "http://127.0.0.1:8081"
SEARCH = "http://127.0.0.1:8888"
