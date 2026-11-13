"""Offline saved-source selection check with the real model; zero API requests."""
import asyncio,json,os,sqlite3,uuid,copy
from pathlib import Path
import httpx
from im.app import create_app
from im.providers.llamacpp import LlamaCpp
from im.retrieval_evidence import clean_markdown,select
ROOT=Path('benchmark-results/tavily-evaluation-20261112')
class Frozen:
 def __init__(self,sources):self.sources=sources
 async def discover(self,q):return copy.deepcopy(self.sources)
 async def enrich(self,sources,q):
  for s in sources:s['selection_text']=clean_markdown(s['excerpt'])
  return select(sources,q)
async def main():
 db=sqlite3.connect('file:/Users/dashspencer/Library/Application Support/InnerMonologue/testing/im.sqlite3?mode=ro',uri=True)
 prompt=db.execute('select text from prompt_versions order by id desc limit 1').fetchone()[0]
 settings={k:json.loads(v) for k,v in db.execute('select key,value from settings')};settings['auto_speak']=False
 for old in [json.loads(l) for l in (ROOT/'runs.jsonl').read_text().splitlines()]:
  if old['index'] not in [1,3,5,6,9]:continue
  sources=[]
  for frame in old['events'].split('\n\n'):
   if frame.startswith('event: sources\n'):sources=json.loads(frame.split('data: ',1)[1]).get('sources',[])
  app=create_app(ROOT/f"offline-{old['index']}",LlamaCpp(),Frozen(sources));app.state.db.save_settings(settings);app.state.db.run('INSERT INTO prompt_versions(text,model) VALUES(?,?)',(prompt,'echo'))
  async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://testserver',timeout=180) as c:
   cid=(await c.post('/api/conversations')).json()['id']
   response=await c.post('/api/chat',json=dict(text=old['question'],conversation_id=cid,turn_id=str(uuid.uuid4()),search_mode='auto'))
   answer=app.state.db.messages(cid)[-1];t=app.state.db.one('select timings from turn_metrics where message_id=?',(answer['id'],))
   row=dict(index=old['index'],question=old['question'],before=old['answer'],answer=answer,status=answer['status'],metrics=json.loads(t['timings']),events=response.text,mode='Offline archived-source replay; no API; source pool is archived kept documents, not all original API results')
   with (ROOT/'offline-replay.jsonl').open('a') as f:f.write(json.dumps(row)+'\n')
   print(old['index'],answer['text'],answer['status'],flush=True)
if __name__=='__main__':asyncio.run(main())
