"""Prepare immutable synthetic speaker references and a pinned local Base model."""
import argparse
import hashlib
import json
import shutil
from pathlib import Path

from im.voice import DESIGNED_VOICES, QWEN_FIXED, REVISIONS

ROOT = Path(__file__).resolve().parents[1]
TEXT = 'I’m here. Take your time, there’s no rush.'


def prepare_references(source, target):
    import soundfile as sf
    target.mkdir(parents=True, exist_ok=True)
    manifest_path = target/'manifest.json'
    manifest = json.loads(manifest_path.read_text()) if manifest_path.exists() else dict(version=1, voices={})
    for voice in DESIGNED_VOICES:
        dest = target/(voice+'.wav')
        previous = manifest['voices'].get(voice)
        if previous:
            if not dest.is_file() or hashlib.sha256(dest.read_bytes()).hexdigest() != previous['sha256']:
                raise ValueError('Existing saved voice differs from its manifest: '+voice)
            continue  # Re-running preparation must never silently change a speaker.
        src = source/(voice+'-warm.wav')
        info = sf.info(src)
        if info.samplerate != 24000 or info.channels != 1 or info.duration < 3:
            raise ValueError('Reference needs at least three seconds of mono 24kHz speech: '+str(src))
        if dest.exists():
            raise ValueError('Unregistered voice recording already exists: '+str(dest))
        shutil.copyfile(src, dest)
        manifest['voices'][voice] = dict(text=TEXT, sha256=hashlib.sha256(dest.read_bytes()).hexdigest(),
            sample_rate=info.samplerate, duration=info.duration, synthetic=True,
            origin='Qwen VoiceDesign warm audition, November 12, 2026')
        pending = manifest_path.with_suffix('.new')
        pending.write_text(json.dumps(manifest, ensure_ascii=False, indent=2)+'\n')
        pending.replace(manifest_path)
    return manifest


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source', type=Path, default=ROOT/'benchmark-results/runtime-search-20261113/voice-auditions')
    p.add_argument('--references-only', action='store_true', help='Freeze existing recordings without downloading the model')
    args = p.parse_args()
    prepare_references(args.source, ROOT/'assets/voices')
    if not args.references_only:
        from huggingface_hub import snapshot_download
        from huggingface_hub.errors import LocalEntryNotFoundError
        options = dict(revision=REVISIONS[QWEN_FIXED],
            allow_patterns=['*.json','*.safetensors','*.txt','*.model','*.tiktoken'])
        try:
            snapshot_download(QWEN_FIXED, local_files_only=True, **options)
        except LocalEntryNotFoundError:
            snapshot_download(QWEN_FIXED, **options)
    print('Saved three fixed synthetic speaker references. Base mode does not support direct emotion instructions.')
    print('Select Qwen3-TTS · saved consistent voices in Test Echo settings to audition; no settings were changed.')


if __name__ == '__main__':
    main()
