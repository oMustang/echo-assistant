"""Warm fixed-voice synthesis and synthetic streaming ASR transport check."""
import json,time,resource
from pathlib import Path
from im.audio_worker import infer
from im.voice import QWEN_TTS,LIVE_ASR
ROOT=Path('benchmark-results/voice-implementation-20261112')
def main():
 ROOT.mkdir(exist_ok=True,parents=True);rows=[]
 for index,(style,text) in enumerate([('neutral','Ready when you are.'),('amused','You really committed to that idea.'),('serious','Give me a second. Something feels off.')]):
  path=ROOT/f'qwen-{style}.wav';tick=time.perf_counter()
  result=infer('tts',dict(model=QWEN_TTS,voice='Ryan',speed=1,text=text,delivery=style,path=str(path),pcm_path=str(path.with_suffix('.pcm'))))
  row=dict(kind='tts',style=style,text=text,**result,total_seconds=time.perf_counter()-tick,max_rss=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
  rows.append(row);print(json.dumps(row),flush=True)
  (ROOT/'voice-benchmark.json').write_text(json.dumps(rows,indent=2))
 import soundfile as sf,numpy as np,scipy.signal
 audio,sr=sf.read(ROOT/'qwen-amused.wav',dtype='float32');audio=scipy.signal.resample_poly(audio,16000,sr).astype('<f4')
 sid='synthetic';infer('stt_start',dict(model=LIVE_ASR,session=sid));parts=[];tick=time.perf_counter()
 for at in range(0,len(audio),2048):
  parts.append(infer('stt_feed',dict(model=LIVE_ASR,session=sid,pcm=audio[at:at+2048].tobytes()))['text'])
 end=time.perf_counter();parts.append(infer('stt_end',dict(model=LIVE_ASR,session=sid))['text'])
 row=dict(kind='synthetic_streaming_asr',text=''.join(parts),seconds=time.perf_counter()-tick,finalize_seconds=time.perf_counter()-end,duration=len(audio)/16000,not_a_microphone_accuracy_test=True)
 rows.append(row);(ROOT/'voice-benchmark.json').write_text(json.dumps(rows,indent=2));print(json.dumps(row),flush=True)
if __name__=='__main__':main()
