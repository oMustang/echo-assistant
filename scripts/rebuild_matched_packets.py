"""Replay reference holdout packets verbatim on the original model."""
import asyncio,json,time,hashlib
from pathlib import Path
from im.providers.llamacpp import LlamaCpp
from im.providers.search_policy import TOOLS
ROOT=Path('benchmark-results/search-rebuild-20261112')
async def main():
 model=LlamaCpp()
 for _ in range(100):
  try:info=await model.inspect('echo');break
  except Exception:await asyncio.sleep(.25)
 else:raise RuntimeError('Original model did not become ready')
 (ROOT/'current-v2-native.json').write_text(json.dumps(info,indent=2))
 # Excluded warm-up, not included in accuracy/latency rows.
 async for _ in model.stream('echo',[dict(role='user',content='Hello.')],dict(max_tokens=16,temperature=0,seed=42)):pass
 source=[json.loads(l) for l in (ROOT/'diagnosis.jsonl').read_text().splitlines()]
 rows=[r for r in source if r['model']=='unsloth27-iq4' and r['case']['id'].startswith('holdout-v2-')]
 for r in rows:
  messages=r['messages'];settings=dict(model='echo',num_ctx=4096,max_tokens=128,temperature=0,seed=42,_tools=TOOLS,_tool_choice='none')
  fitted,budget=await model.fit_context(messages,settings)
  assert fitted==messages,'Input was changed; comparison invalid'
  tick=time.perf_counter();answer='';first=None;usage={}
  async for event in model.stream('echo',messages,settings,tools=TOOLS):
   if event.content and first is None:first=time.perf_counter()-tick
   answer+=event.content
   if event.terminal:usage=event.usage
  row=dict(model='current-v2',case=r['case'],condition=r['condition'],answer=answer,first_text=first,total=time.perf_counter()-tick,usage=usage,budget=budget,messages=messages,packet_sha256=hashlib.sha256(json.dumps(messages,sort_keys=True).encode()).hexdigest())
  with (ROOT/'diagnosis.jsonl').open('a') as f:f.write(json.dumps(row)+'\n')
  print(r['case']['id'],r['condition'],answer,flush=True)
asyncio.run(main())
