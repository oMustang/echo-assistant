"""Real local SearXNG -> page reader -> saved Echo personality benchmark."""
import asyncio, json, sqlite3, time, argparse
from pathlib import Path
from datetime import datetime, timezone
import httpx
from im.config import data_dir, DEFAULTS, OLLAMA
from im.context import ContentFilter
from im.providers.search_policy import answer_turn
import im.providers.search as search
from benchmark_latency import Recorder, fingerprint, sample_memory, percentile

QUESTIONS = [
'Search for one Seattle brewery known for German-style beer. Give one recommendation with a source.',
'Search for Chuckanut Brewery Seattle location and opening hours.',
'Search for one Portland brewery that makes pilsner. Recommend one.',
'Search for Wayfinder Beer Portland address and opening hours.',
'Search for one San Diego brewery making traditional lagers.',
'Search for Ballard Seattle stores selling raw selvedge denim. Recommend one.',
'Search for Blue Owl Workshop Seattle address and opening hours.',
'Search for the difference between Iron Heart 634S and 666S jeans fits.',
'Search for Naked and Famous Weird Guy denim fit measurements.',
'Search for one Portland store stocking Japanese selvedge denim.',
'Search for Seattle weather tomorrow, including precipitation probability.',
'Search for Portland Oregon weather tomorrow, including temperature.',
'Search for San Diego weather tomorrow and whether rain is expected.',
'Search for National Weather Service Seattle forecast this weekend.',
'Search for current Mount Rainier road closures on the official park site.',
'Search for the recommended engine oil specification for a 2011 BMW 328i gasoline engine.',
'Search for the tire pressures for a 2015 Mazda MX-5 with factory tires; note any missing trim details.',
'Search for the official maintenance schedule for a 2020 Toyota Corolla.',
'Search for 2011 BMW 328i N52 common oil leaks; cite your sources.',
'Search for Michelin Pilot Sport 4S versus Continental ExtremeContact Sport 02 wet performance.'
]

async def main():
    ap=argparse.ArgumentParser();ap.add_argument('--limit',type=int,default=20); ap.add_argument('--quick',action='store_true'); ap.add_argument('--runtime',choices=['ollama','llamacpp']); args=ap.parse_args()
    out=Path('benchmark-results')/datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S-live-search');out.mkdir(mode=0o700)
    settings=DEFAULTS.copy(); prefs=[]
    with sqlite3.connect((data_dir()/'im.sqlite3').as_uri()+'?mode=ro',uri=True) as db:
        settings.update({k:json.loads(v) for k,v in db.execute('SELECT key,value FROM settings')})
        prompt=db.execute('SELECT text FROM prompt_versions ORDER BY id DESC LIMIT 1').fetchone()[0]
        prefs=[dict(text=t,enabled=bool(e)) for t,e in db.execute('SELECT text,enabled FROM preferences')]
    settings['num_ctx']=4096
    if args.runtime:settings['runtime']=args.runtime
    meta=dict(runtime=settings['runtime'],context=4096,model=settings['model'],max_tokens=settings['max_tokens'],sampling='saved/model defaults',prompt_sha256=fingerprint(prompt),speech='excluded',frontend='backend stream only; UI render not measured',settings_hash=fingerprint(Path('search-config/settings.yml').read_text()))
    model=Recorder(settings['runtime']);info=await model.inspect(settings['model']);meta['details']=info.get('details')
    if settings['runtime']=='llamacpp':settings['num_ctx']=info['context'];meta['context']=info['context']
    (out/'metadata.json').write_text(json.dumps(meta,indent=2))
    original_client=httpx.AsyncClient; original_reader=search.read_page; events=[]
    async def response_hook(response):
        if response.request.url.port==8888:
            await response.aread()
            event=dict(kind='searxng',url=str(response.request.url),status=response.status_code,seconds=time.perf_counter()-response.request.extensions['bench_start'])
            try:
                payload=response.json();event.update(result_count=len(payload.get('results',[])),unresponsive_engines=payload.get('unresponsive_engines'))
            except Exception: pass
            events.append(event)
    async def request_hook(request): request.extensions['bench_start']=time.perf_counter()
    class Client(original_client):
        def __init__(self,*a,**kw):
            kw['event_hooks']={'request':[request_hook],'response':[response_hook]};super().__init__(*a,**kw)
    async def reader(url):
        tick=time.perf_counter();event=dict(kind='page',url=url)
        try:
            text=await original_reader(url);event['characters']=len(text);return text
        except BaseException as e: event['error']=type(e).__name__;raise
        finally: event['seconds']=time.perf_counter()-tick;events.append(event)
    search.httpx.AsyncClient=Client;search.read_page=reader
    retrieval=search.Search();stop=asyncio.Event();sampler=asyncio.create_task(sample_memory(out,stop));rows=[]
    print('Results:',out,flush=True)
    async def run(case,q,history=None,replay=None,edited=False):
        events.clear();f=ContentFilter();first=None;status={};done={};sources=[];packet='';model.request={};tick=time.perf_counter();generation=None;error=None
        class Replay:
            async def discover(self,q): return replay
            async def enrich(self,s,q): return s
        try:
            async for chunk in answer_turn(model,Replay() if replay is not None else retrieval,prompt+ ('\nUse one sentence for this isolated test.' if edited else ''),prefs,history or [],q,settings,'always'):
                status.update(chunk.get('_status',{}))
                if status.get('state')=='generating' and generation is None:generation=time.perf_counter()-tick
                if '_sources' in chunk:sources=chunk['_sources']
                if '_packet' in chunk:packet=chunk['_packet']
                old=f.reset_count;v=f.feed(chunk.get('message',{}).get('content',''))
                if old!=f.reset_count:first=None
                if v.strip() and first is None:first=time.perf_counter()-tick
                if chunk.get('done'):done={k:v for k,v in chunk.items() if k!='message'}
            f.feed('',final=True)
        except Exception as e:error=repr(e)
        row=dict(case=case,question=q,answer=f.visible.strip(),status=status,sources=sources,packet=packet,request=model.request,telemetry=done,events=list(events),first_text_seconds=first,total_seconds=time.perf_counter()-tick,retrieval_and_build_seconds=generation,post_retrieval_first_seconds=first-generation if first is not None and generation is not None else None,error=error,filter_resets=f.reset_count)
        rows.append(row)
        with (out/'runs.jsonl').open('a') as log:log.write(json.dumps(row)+'\n')
        print(case,'first',round(first,3) if first else None,'search',status.get('search_seconds'),'prefill',done.get('prompt_eval_duration',0)/1e9,'answer',row['answer'][:200],flush=True)
        return row
    try:
        for i,q in enumerate(QUESTIONS[:args.limit]):await run(f'live-{i:02d}',q)
        if args.quick:return
        for i in range(min(3,args.limit)):
            await run(f'repeat-{i}',QUESTIONS[i])
            await run(f'replay-{i}',QUESTIONS[i],replay=rows[i]['sources'])
        h=[]
        for i,q in enumerate([QUESTIONS[0], 'What brewery did you recommend, and what hours can you verify?',QUESTIONS[5], 'What store did you recommend? Find its address.',QUESTIONS[15], 'Which oil specification did you find?']):
            r=await run(f'conversation-{i}',q,h)
            h.extend([dict(role='user',text=q,context_packet=r['packet'],status='complete'),dict(role='assistant',text=r['answer'],status='complete')])
        await run('personality-edit',QUESTIONS[0],edited=True)
        await run('resume',QUESTIONS[0],h)
        if settings['runtime'] != 'ollama':return
        # Explicit unload polling: API residency, not a claim about settled Metal footprint.
        lifecycle=[]
        async with original_client(base_url=OLLAMA,trust_env=False,timeout=180) as c:
            for i in range(3):
                t=time.perf_counter();res=await c.post('/api/generate',json={'model':settings['model'],'keep_alive':0});res.raise_for_status();ack=time.perf_counter()-t
                samples=[]
                for _ in range(40):
                    res=await c.get('/api/ps');res.raise_for_status();samples.append(dict(seconds=time.perf_counter()-t,models=res.json()['models']))
                    if not res.json()['models']:break
                    await asyncio.sleep(.25)
                lifecycle.append(dict(trial=i,ack_seconds=ack,absent_seconds=samples[-1]['seconds'] if not samples[-1]['models'] else None,polls=samples))
                await run(f'reload-search-{i}',QUESTIONS[i],replay=rows[i]['sources'])
        (out/'unload.json').write_text(json.dumps(lifecycle,indent=2))
    finally:
        stop.set();await sampler
        summary={}
        for group in ('live','repeat','replay','conversation','personality-edit','resume','reload-search'):
            selected=[r for r in rows if r['case']==group or r['case'].startswith(group+'-')]
            summary[group]={'count':len(selected)}
            for name,values in [('first_text_seconds',[r['first_text_seconds'] for r in selected]),('search_seconds',[r['status'].get('search_seconds') for r in selected]),('prefill_seconds',[r['telemetry'].get('prompt_eval_duration',0)/1e9 for r in selected]),('total_seconds',[r['total_seconds'] for r in selected])]:summary[group][name]={'median':percentile(values,.5),'p95':percentile(values,.95)}
        (out/'summary.json').write_text(json.dumps(summary,indent=2))
        print('Finished',out,flush=True)

if __name__=='__main__':asyncio.run(main())
