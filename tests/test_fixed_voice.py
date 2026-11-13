import importlib.util
import json
import sys
import types
from pathlib import Path

import numpy as np
import pytest
import soundfile as sf

from im.voice import QWEN_FIXED, DESIGNED_VOICES, fixed_reference


def prepare_module():
    spec = importlib.util.spec_from_file_location('prepare_fixed_voices', Path(__file__).resolve().parents[1]/'scripts/prepare_fixed_voices.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def saved_voices(tmp_path):
    src = tmp_path/'auditions'; src.mkdir()
    target = tmp_path/'saved'
    for i, voice in enumerate(DESIGNED_VOICES):
        sf.write(src/(voice+'-warm.wav'), np.ones(80000)*(.05*i), 24000)
    prepare_module().prepare_references(src, target)
    return target


def test_preparation_freezes_recordings_and_detects_later_modification(tmp_path):
    src = tmp_path/'auditions'; src.mkdir()
    target = tmp_path/'saved'
    for voice in DESIGNED_VOICES:
        sf.write(src/(voice+'-warm.wav'), np.zeros(80000), 24000)
    prepare = prepare_module().prepare_references
    first = prepare(src, target)
    sf.write(src/'soft-american-warm.wav', np.ones(80000)*.25, 24000)
    assert prepare(src, target) == first
    (target/'soft-american.wav').write_bytes(b'corrupt')
    with pytest.raises(ValueError, match='differs'):
        prepare(src, target)


def test_fixed_synthesis_reuses_reference_and_never_redesigns_speaker(tmp_path, monkeypatch, saved_voices):
    import im.audio_worker as audio
    import im.voice as voices
    monkeypatch.setattr(voices, 'fixed_reference', lambda voice: fixed_reference(voice, saved_voices))
    captured = []
    class Model:
        def generate(self, **options):
            captured.append(options)
            yield types.SimpleNamespace(audio=np.zeros(2400, dtype=np.float32), sample_rate=24000, token_count=3)
    core = types.ModuleType('mlx.core'); core.float32 = np.float32
    mlx = types.ModuleType('mlx'); mlx.core = core
    monkeypatch.setitem(sys.modules, 'mlx', mlx)
    monkeypatch.setitem(sys.modules, 'mlx.core', core)
    monkeypatch.setattr(audio, '_models', {QWEN_FIXED: Model()})
    for i, delivery in enumerate(('warm', 'laugh')):
        result = audio.infer('tts', dict(model=QWEN_FIXED, voice='soft-american', speed=1,
            text='A different sentence.' if i else 'Hello there.', delivery=delivery, path=str(tmp_path/f'{i}.wav')))
        assert result['audio_seconds'] > 0
    assert captured[0]['ref_audio'] == captured[1]['ref_audio'] == fixed_reference('soft-american', saved_voices)['ref_audio']
    assert captured[0]['ref_text'] == captured[1]['ref_text']
    assert all('instruct' not in o and 'voice' not in o for o in captured)
    assert all(o['stream'] and o['max_tokens'] for o in captured)


@pytest.mark.parametrize('voice', list(DESIGNED_VOICES))
def test_frozen_references_have_transcripts_and_distinct_recordings(voice, saved_voices):
    reference = fixed_reference(voice, saved_voices)
    assert Path(reference['ref_audio']).is_file()
    assert reference['ref_text'] == prepare_module().TEXT


def test_reference_reader_rejects_modified_audio(saved_voices):
    (saved_voices/'soft-american.wav').write_bytes(b'corrupt')
    with pytest.raises(ValueError, match='integrity'):
        fixed_reference('soft-american', saved_voices)
