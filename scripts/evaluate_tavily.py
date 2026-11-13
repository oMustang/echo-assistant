"""Bounded real Tavily + current-model application evaluation; isolated chats."""
import asyncio,json,sqlite3,time,os,uuid
from pathlib import Path
import httpx
from im.app import create_app
from im.providers.llamacpp import LlamaCpp
from im.providers.search import Search
ROOT=Path('benchmark-results/tavily-evaluation-20261112');ROOT.mkdir(parents=True,exist_ok=True)
CASES=[
 ['Hello Echo.'],
 ['Do a search for the National Portrait Gallery Washington DC opening hours.'],
 ['Look up the address of the New York Public Library Stephen A Schwarzman Building.'],
 ['Search for Museum of Science Boston child admission prices.','What ages does that ticket cover?'],
 ['Where can I buy used books in Ballard, Seattle?'],
 ['Do a search for Desert Botanical Garden Phoenix Sunday opening hours.'],
 ['Look up the main span length of the George Washington Bridge.'],
 ['Search for a bicycle repair shop in Green Lake, Seattle.'],
 ['Can you find whether Seattle Asian Art Museum opens on Monday?'],
 ['Search for the tallest tree species according to the National Park Service.'],
 ['Pick a color for your robot ears.'],
]
async def main():
 os.environ['IM_SEARCH_PROVIDER']='tavily';os.environ['IM_SEARCH_DESIGN']='legacy';os.environ.pop('IM_SEARCH_RECOVERY',None)
 c=sqlite3.connect('file:/Users/dashspencer/Library/Application Support/InnerMonologue/testing/im.sqlite3?mode=ro',uri=True)
 settings={k:json.loads(v) for k,v in c.execute('select key,value from settings')};settings['auto_speak']=False
 prompt=c.execute('select text from prompt_versions order by id desc limit 1').fetchone()[0]
 model=LlamaCpp();native=await model.inspect('echo');retrieval=Search();retrieval.trial_limit=9;retrieval.trial_requests=0
 app=create_app(ROOT/'isolated',model,retrieval);app.state.db.save_settings(settings);app.state.db.run('INSERT INTO prompt_versions(text,model) VALUES(?,?)',(prompt,'echo'))
 (ROOT/'settings.json').write_text(json.dumps(dict(settings=settings,native=native,trial_limit=9,provider='Tavily keyless basic3results rawmarkdown answerfalse',mode='real network + application + current model; no TTS in this stage'),indent=2))
 async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://testserver',timeout=180) as client:
  index=0
  for group in CASES:
   if retrieval.trial_requests>=retrieval.trial_limit or getattr(retrieval,'tavily_blocked',False):
    if group!=CASES[-1]:continue
   cid=(await client.post('/api/conversations')).json()['id']
   for text in group:
    tick=time.perf_counter();response=await client.post('/api/chat',json=dict(text=text,conversation_id=cid,turn_id=str(uuid.uuid4()),search_mode='auto'))
    message=app.state.db.messages(cid)[-1];m=app.state.db.one('select timings from turn_metrics where message_id=?',(message['id'],));metrics=json.loads(m['timings']) if m else {}
    row=dict(index=index,warmup=index==0,question=text,answer=message['text'],status=message['status'],seconds=time.perf_counter()-tick,metrics=metrics,sources=message.get('sources'),trace=getattr(retrieval,'trace',{}),requests_used=getattr(retrieval,'trial_requests',0),events=response.text)
    with (ROOT/'runs.jsonl').open('a') as saved:saved.write(json.dumps(row)+'\n')
    print(index,text,'=>',message['text'],round(row['seconds'],2),message['status'],'requests',row['requests_used'],flush=True)
    index+=1
    if getattr(retrieval,'tavily_blocked',False):break
    await asyncio.sleep(1)
if __name__=='__main__':asyncio.run(main())
