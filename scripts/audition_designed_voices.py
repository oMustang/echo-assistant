"""Local Qwen VoiceDesign listening set; no reference recordings or cloning."""
import html,json,time
from pathlib import Path
from im.audio_worker import infer
from im.voice import QWEN_DESIGN,DESIGNED_VOICES

ROOT=Path('benchmark-results/runtime-search-20261113/voice-auditions')
LINES=[('warm','I’m here. Take your time, there’s no rush.'),
       ('amused','Okay, that was better than I expected.'),
       ('laugh','You really did build me a little hat.')]

def main():
 ROOT.mkdir(parents=True,exist_ok=True);rows=[]
 for voice in DESIGNED_VOICES:
  for delivery,text in LINES:
   path=ROOT/f'{voice}-{delivery}.wav';tick=time.perf_counter()
   result=infer('tts',dict(model=QWEN_DESIGN,voice=voice,speed=1,text=text,delivery=delivery,path=str(path)))
   row=dict(voice=voice,delivery=delivery,text=text,path=str(path.resolve()),**result,wall_seconds=time.perf_counter()-tick)
   rows.append(row);(ROOT/'timings.json').write_text(json.dumps(rows,indent=2));print(json.dumps(row),flush=True)
 page=['<!doctype html><meta charset="utf-8"><title>Echo custom voice auditions</title><style>body{font:18px system-ui;max-width:850px;margin:40px auto;background:#15171b;color:#eee}article{padding:14px;border-bottom:1px solid #444}audio{width:100%}p{line-height:1.5}</style><h1>Echo custom voice auditions</h1><p>Qwen VoiceDesign, generated entirely on this Mac. Compare the same three lines across accents. These are voice descriptions, not trained speaker identities: listen for consistency across lines. No voice has been selected for production.</p>']
 for row in rows:
  page.append(f'<article><h2>{html.escape(row["voice"])} · {row["delivery"]}</h2><p>{html.escape(row["text"])}</p><audio controls preload="none" src="{Path(row["path"]).name}"></audio></article>')
 (ROOT/'index.html').write_text('\n'.join(page))

if __name__=='__main__':main()
