"""Matched, uncached real-Echo provider comparison using isolated chat databases."""
import argparse, asyncio, json, os, sqlite3, statistics, time, uuid
from pathlib import Path
import httpx
from im.app import create_app
from im.providers.llamacpp import LlamaCpp
from im.providers.search import Search

CASES = [
    'Search for the Gateway Arch official height in feet.',
    'Do a search to find out whether the Louvre is open on Tuesdays.',
    'Search for the year the Tower Bridge in Sacramento opened.',
    'Do a search for a bakery in Wedgwood, Seattle. Give its address.',
    'Search for a used bookstore in downtown Tacoma and give its address.',
    'Look up the adult admission price at the Bloedel Reserve on Bainbridge Island.',
]

async def main(args):
    root=Path('/Users/dashspencer/Library/Application Support/InnerMonologue/testing')
    with sqlite3.connect((root/'im.sqlite3').as_uri()+'?mode=ro',uri=True) as c:
        settings={k:json.loads(v) for k,v in c.execute('SELECT key,value FROM settings')}
        prompt=c.execute('SELECT text FROM prompt_versions ORDER BY id DESC LIMIT 1').fetchone()[0]
    settings.update(auto_speak=False,temperature=0,seed=42)
    out=args.output/args.provider;out.mkdir(parents=True,exist_ok=True)
    os.environ['IM_SEARCH_PROVIDER']=args.provider
    os.environ.pop('IM_SEARCH_RECOVERY',None)
    model=LlamaCpp();native=await model.inspect('echo');retrieval=Search()
    app=create_app(out/'isolated',model,retrieval);db=app.state.db
    db.save_settings(settings);db.run('INSERT INTO prompt_versions(text,model) VALUES(?,?)',(prompt,'echo'))
    (out/'configuration.json').write_text(json.dumps(dict(settings=settings,native=native,provider=args.provider,cases=CASES,scope='actual app and local LLM; text timing, excludes TTS/playback',cache='no repeated queries; application caches cleared per turn'),indent=2))
    rows=[]
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://testserver',timeout=180) as client:
        for i,text in enumerate(['Hello Echo.']+CASES):
            retrieval.cache.clear();retrieval.pages.clear()
            cid=(await client.post('/api/conversations')).json()['id']
            tick=time.perf_counter()
            response=await client.post('/api/chat',json=dict(text=text,conversation_id=cid,turn_id=str(uuid.uuid4()),search_mode='auto'))
            answer=db.messages(cid)[-1];record=db.one('SELECT timings FROM turn_metrics WHERE message_id=?',(answer['id'],))
            row=dict(index=i,warmup=i==0,question=text,answer=answer['text'],status=answer['status'],seconds=time.perf_counter()-tick,metrics=json.loads(record['timings']) if record else {},sources=answer.get('sources'),trace=dict(getattr(retrieval,'trace',{})),events=response.text)
            rows.append(row)
            (out/'runs.json').write_text(json.dumps(rows,indent=2))
            print(json.dumps({k:row[k] for k in ('index','question','answer','status','seconds','trace')}),flush=True)
            if getattr(retrieval,'parallel_blocked',False) or getattr(retrieval,'tavily_blocked',False):break
    valid=[r for r in rows if not r['warmup']]
    completed=[r for r in valid if r['status']=='complete' and r['answer'].strip()]
    summary={'provider':args.provider,'attempted':len(valid),'completed':len(completed),'all_attempts_total_seconds_median':statistics.median(r['seconds'] for r in valid),'completed_text_total_seconds_median':statistics.median(r['seconds'] for r in completed) if completed else None}
    for key in ('route_seconds','search_seconds','first_text_seconds','prompt_processing_seconds','answer_generation_seconds'):
        values=[r['metrics'][key] for r in valid if isinstance(r['metrics'].get(key),(int,float))]
        if values:summary[key+'_median']=statistics.median(values)
    (out/'summary.json').write_text(json.dumps(summary,indent=2));print('SUMMARY',json.dumps(summary),flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--provider',choices=['parallel','tavily','parallel-api'],required=True);p.add_argument('--output',type=Path,default=Path('benchmark-results/runtime-search-20261113'));asyncio.run(main(p.parse_args()))
