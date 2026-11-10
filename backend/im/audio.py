import asyncio, array, math, sys, wave
from pathlib import Path


async def normalize(source: Path, target: Path):
    try:
        proc = await asyncio.create_subprocess_exec(
            "ffmpeg",
            "-v",
            "error",
            "-nostdin",
            "-y",
            "-i",
            str(source),
            "-vn",
            "-ac",
            "1",
            "-ar",
            "16000",
            "-t",
            "61",
            "-c:a",
            "pcm_s16le",
            str(target),
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.PIPE,
        )
    except FileNotFoundError:
        raise ValueError("ffmpeg is missing. Install it with brew install ffmpeg.")
    try:
        _, err = await asyncio.wait_for(proc.communicate(), 20)
    except BaseException:
        proc.kill()
        await proc.wait()
        raise
    if proc.returncode:
        raise ValueError("Recording could not be decoded. Try recording again.")
    with wave.open(str(target), "rb") as w:
        duration = w.getnframes() / w.getframerate()
        if duration > 60.1:
            raise ValueError("Recording exceeds 60 seconds")
        samples = array.array("h", w.readframes(w.getnframes()))
        if sys.byteorder != "little":
            samples.byteswap()
    # Count voiced 20ms frames; reject silence before sending it to ASR.
    voiced = 0
    for i in range(0, len(samples), 320):
        frame = samples[i : i + 320]
        if frame and math.sqrt(sum(x * x for x in frame) / len(frame)) > 180:
            voiced += len(frame) / 16000
    if duration < 0.25 or voiced < 0.2:
        raise ValueError(
            "No clear speech detected. Move closer to the microphone and try again."
        )
    return duration
