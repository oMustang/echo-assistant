"""Compare evidence formatting on captured live results, with unchanged personality."""
import asyncio,json,sqlite3,time,re
from pathlib import Path
from im.config import data_dir,DEFAULTS
from im.context import ContentFilter
import im.providers.search_policy as policy
from benchmark_latency import Recorder,fingerprint

async def main():
 p=Path('benchmark-results/20261110-203408-live-search')
 while not (p/'summary.json').exists():await asyncio.sleep(2)
 captured=[json.loads(s) for s in (p/'runs.jsonl').read_text().splitlines()]
 cases=[r for r in captured if r['case'].startswith('live-') and r['sources']][:6]
 with sqlite3.connect((data_dir()/'im.sqlite3').as_uri()+'?mode=ro',uri=True) as db:
  settings=DEFAULTS|{k:json.loads(v) for k,v in db.execute('select key,value from settings')};prompt=db.execute('select text from prompt_versions order by id desc limit 1').fetchone()[0]
  prefs=[dict(text=t,enabled=bool(e)) for t,e in db.execute('select text,enabled from preferences')]
 settings['num_ctx']=4096;model=Recorder(settings['runtime']);original=policy.build_context;rows=[]
 def compact(*a,**kw):
  messages,sources,budget=original(*a,**kw)
  # Remove URL path/query and retrieval timestamp overhead only; preserve every excerpt.
  messages[-1]['content']=re.sub(r'URL: (https?://[^/\s]+)[^\n]*\nRetrieved: [^\n]*\n',r'Source: \1\n',messages[-1]['content'])
  return messages,sources,budget
 for repeat in range(2):
  for variant in (('baseline','compact') if repeat==0 else ('compact','baseline')):
   policy.build_context=compact if variant=='compact' else original
   for case in cases:
    class Replay:
     async def discover(self,q):return case['sources']
     async def enrich(self,s,q):return s
    tick=time.perf_counter();first=None;f=ContentFilter();done={}
    async for chunk in policy.answer_turn(model,Replay(),prompt,prefs,[],case['question'],settings,'always'):
     v=f.feed(chunk.get('message',{}).get('content',''))
     if v.strip() and first is None:first=time.perf_counter()-tick
     if chunk.get('done'):done={k:v for k,v in chunk.items() if k!='message'}
    f.feed('',final=True)
    row=dict(variant=variant,repeat=repeat,case=case['case'],question=case['question'],answer=f.visible.strip(),words=len(f.visible.split()),first_text_seconds=first,total_seconds=time.perf_counter()-tick,telemetry=done,prompt_sha256=fingerprint(prompt))
    rows.append(row)
    with (p/'formatting-replay.jsonl').open('a') as log:log.write(json.dumps(row)+'\n')
    print(variant,repeat,case['case'],round(first or 0,3),row['answer'],flush=True)
 policy.build_context=original

if __name__=='__main__':asyncio.run(main())
