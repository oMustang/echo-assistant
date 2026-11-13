"""Voice identities and bounded delivery metadata; no extra language-model call."""
from dataclasses import replace
import re

QWEN_TTS = 'mlx-community/Qwen3-TTS-12Hz-1.7B-CustomVoice-8bit'
QWEN_FIXED = 'mlx-community/Qwen3-TTS-12Hz-1.7B-Base-8bit'
QWEN_DESIGN = 'mlx-community/Qwen3-TTS-12Hz-1.7B-VoiceDesign-8bit'
DESIGNED_VOICES = {
    'soft-american': 'An adult woman with a soft, clear, warm midrange voice and a natural neutral American English accent. Relaxed, intimate conversational delivery, gently expressive. No breathy whisper, exaggerated sweetness, or announcer voice.',
    'soft-british': 'An adult woman with a soft, clear, warm midrange voice and a natural modern southern British English accent. Relaxed, intimate conversational delivery, gently expressive. No breathy whisper, exaggerated poshness, or announcer voice.',
    'soft-german': 'An adult woman speaking fluent English with a gentle, natural German accent and a soft, clear, warm midrange voice. Relaxed, intimate conversational delivery, gently expressive. No caricature, breathy whisper, or announcer voice.',
}
QWEN_MODELS = (QWEN_TTS, QWEN_DESIGN, QWEN_FIXED)
LIVE_ASR = 'mlx-community/nemotron-3.5-asr-streaming-0.6b-8bit'
REVISIONS = {QWEN_FIXED:'e7dd0585652209fa0d7783659aad4e8a324de11c',
             QWEN_TTS:'41d3337e8b7f2843a75841595fc14e4b9a7a4b96',
             QWEN_DESIGN:'f90d617701d9f7f4ca499291e0b57f2b3c2fd2ee',
             LIVE_ASR:'7279359e4481b5e9e185a318bd618e429c6d86cd'}
QWEN_VOICES = ['Ryan', 'Aiden', 'Vivian', 'Serena']  # Read compatibility for older settings only.


def voices_for(model):
    if model in (QWEN_DESIGN, QWEN_FIXED):return list(DESIGNED_VOICES)
    if model == QWEN_TTS:return QWEN_VOICES
    from .config import VOICES
    return VOICES

def fixed_reference(voice, root=None):
    """Resolve and verify an immutable synthetic speaker recording; never redesign it."""
    import hashlib, json
    from pathlib import Path
    if voice not in DESIGNED_VOICES:
        raise ValueError('Unknown saved voice.')
    root = Path(root) if root is not None else Path(__file__).resolve().parents[2]/'assets'/'voices'
    try:
        manifest = json.loads((root/'manifest.json').read_text())
        entry = manifest['voices'][voice]
        path = root/(voice+'.wav')
        if hashlib.sha256(path.read_bytes()).hexdigest() != entry['sha256']:
            raise ValueError('Saved voice recording failed its integrity check.')
        if not isinstance(entry['text'], str) or not entry['text'].strip():
            raise ValueError('Saved voice has no transcript.')
    except (OSError, KeyError, json.JSONDecodeError):
        raise ValueError('Saved voices are not prepared. Run scripts/prepare-fixed-voices first.') from None
    return dict(ref_audio=str(path), ref_text=entry['text'])

DELIVERY = {
    'neutral': 'Speak softly and naturally, with gentle conversational delivery.',
    'warm': 'Speak warmly and gently, with relaxed conversational pacing.',
    'amused': 'Sound softly amused, with a smile in the voice and understated humor.',
    'excited': 'Sound pleased and energized, without shouting or exaggerated enthusiasm.',
    'serious': 'Speak calmly and seriously, with restrained emphasis.',
    'quiet': 'Speak softly and intimately, while remaining clear.',
    'sigh': 'Begin with one brief soft sigh, then say the supplied words gently. No extended breath or extra words.',
    'pause': 'Use one brief thoughtful pause, then speak naturally and softly.',
    'laugh': 'Give one tiny soft chuckle lasting less than half a second, then say the supplied words. No repeated he-he or extended laughter.',
}
VOICE_RULES = ''' For each spoken answer, begin with exactly one appropriate delivery cue:
[[voice:neutral]], [[voice:warm]], [[voice:amused]], [[voice:excited]],
[[voice:serious]], [[voice:quiet]], [[voice:sigh]], [[voice:pause]], or [[voice:laugh]].
Use warm, amused, excited, serious or quiet delivery whenever the exchange gives
you a reason. Let ordinary conversation sound interested and expressive; neutral
is for matter-of-fact information, not the automatic default. Match the user's
mood without adding cheerful filler or extra words. Use sigh, pause and laugh
as occasional brief reactions when they fit, never on every turn.
Choose delivery from this exchange, not a stock
cheerful assistant persona. Then give your short spoken reply in your established
character. Do not explain the cue or add other stage directions. Tool calls have no cue.
The application removes delivery metadata before displaying or speaking the words.'''


def speech_token_budget(text, delivery='neutral'):
    """Bound audio-code runaway; this never truncates the written response."""
    words = len(re.findall(r"\S+", text))
    return min(512, max(64, words*10+24) + (8 if delivery in ('sigh','pause','laugh') else 0))


class DeliveryFilter:
    """Resolve a small leading header incrementally; preserve ordinary bracketed text."""
    def __init__(self):
        self.pending = ''
        self.resolved = False
        self.style = 'neutral'
        self.trim = False

    def feed(self, text, final=False):
        if self.resolved:
            if self.trim:
                text = text.lstrip()
                self.trim = not bool(text)
            return text
        self.pending += text
        candidate = self.pending.lstrip()
        prefix = '[[voice:'
        if not candidate and not final:
            return ''
        if prefix.startswith(candidate) and not final:
            return ''
        if candidate.startswith(prefix):
            end = candidate.find(']]')
            if end < 0:
                if len(candidate) > 48 or final:
                    raise ValueError('Incomplete voice delivery cue; no cue was spoken.')
                return ''
            value = candidate[len(prefix):end]
            self.style = value if value in DELIVERY else 'neutral'
            output = candidate[end+2:].lstrip()
            self.trim = not bool(output)
        else:
            output = self.pending
        self.pending = ''
        self.resolved = True
        return output


async def voice_stream(model, name, messages, options, tools=None):
    enabled = options.get('tts_model') in QWEN_MODELS
    parser = DeliveryFilter() if enabled else None
    async for event in model.stream(name, messages, options, tools=tools):
        if parser:
            content = parser.feed(event.content, final=event.terminal)
            yield replace(event, content=content, delivery=parser.style)
        else:
            yield event
