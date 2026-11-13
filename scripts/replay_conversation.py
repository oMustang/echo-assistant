"""Live native-model regression replay. Fixture evidence by default; real search is opt-in."""
import argparse,asyncio,json,sqlite3,time
from datetime import datetime,timezone
from pathlib import Path
import httpx
from im.app import create_app
from im.config import data_dir
from im.db import DB
from im.providers.llamacpp import LlamaCpp
from im.providers.search import Search
from im.retrieval_router import route

CASES = [
 ['Hey echo', 'I upgraded you to a new model', 'not at all!', 'yea'],
 ['Can you search reddit and find me some selvedge denim stores in seattle?',
  'Why could you only get snippets?', 'Any ideas for a fix in the code?'],
 ['Im playing West Seattle golf course tomorrow. Whats the longest hole?',
  'Why didnt you do the search the first time?',
  'Can you find a salvage denim store in Seattle?', 'Okay, search for it.'],
 ['Can you see what the weather will be tomorrow in seattle?', 'Any rain?', 'Check',
  'Then run it', 'See if its raining in Seattle tomorrow', 'Try again'],
 ["Echo, I'm building you a head, little robot. What characteristics would you like it to have?",
  'I meant a design for a desk robot, not a golf companion.'],
]

class Fixtures:
    async def discover(self, query):
        return [dict(number=1,title='Synthetic regression fixture',
            url='https://www.reddit.com/r/example/comments/fixture',
            excerpt='SYNTHETIC TEST DATA, NOT REAL PUBLIC FACTS: Cedar Denim is a Seattle selvedge denim store. '
                    'For the fictional course fixture, hole 7 is longest at 550 yards. '
                    'For the fictional Seattle weather fixture, tomorrow has a 70% chance of rain.',
            snippet_only=True,retrieved='synthetic fixture')]
    async def enrich(self,sources,query):return sources

async def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--live-search',action='store_true')
    parser.add_argument('--cases',type=Path,help='JSON array of conversations; first turn is warm-up')
    parser.add_argument('--repeat',type=int,default=1)
    parser.add_argument('--fresh',action='store_true',help='Clear retrieval caches each turn; no warm-query speed claims')
    parser.add_argument('--controlled',action='store_true',help='Force temperature zero and seed42')
    args=parser.parse_args()
    selected=data_dir()
    if not (selected/'testing').is_dir() and not (selected/'llamacpp-manifest.json').exists():
        raise SystemExit('Prepare and start the native test server first')
    if (selected/'testing').is_dir():selected=selected/'testing'
    with sqlite3.connect((selected/'im.sqlite3').as_uri()+'?mode=ro',uri=True) as source:
        personality=source.execute('SELECT text FROM prompt_versions ORDER BY id DESC LIMIT 1').fetchone()[0]
        settings={k:json.loads(v) for k,v in source.execute('SELECT key,value FROM settings')}
    model=LlamaCpp()
    info=await model.inspect('echo')
    settings.update(runtime='llamacpp',num_ctx=info['context'])
    if args.controlled: settings.update(temperature=0,seed=42)
    out=Path('benchmark-results')/datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S-conversation-replay')
    out.mkdir(parents=True,mode=0o700)
    retrieval=Search() if args.live_search else Fixtures()
    app=create_app(out/'isolated',model,retrieval)
    app.state.db.save_settings(settings)
    app.state.db.run('INSERT INTO prompt_versions(text,model) VALUES(?,?)',(personality,'echo'))
    (out/'settings.json').write_text(json.dumps(dict(settings=settings,native=info),indent=2))
    cases=json.loads(args.cases.read_text()) if args.cases else CASES
    rows=[]
    import uuid
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://testserver',timeout=180) as client:
        for group in cases * args.repeat:
            cid=(await client.post('/api/conversations')).json()['id']
            for question in group:
                if args.fresh and args.live_search:
                    retrieval.cache.clear(); retrieval.pages.clear()
                tick=time.perf_counter()
                response=await client.post('/api/chat',json={'text':question,'conversation_id':cid,'turn_id':str(uuid.uuid4()),'search_mode':'auto'})
                messages=app.state.db.messages(cid)
                answer=messages[-1] if messages else {}
                metrics=app.state.db.one('SELECT timings FROM turn_metrics WHERE message_id=?',(answer.get('id'),))
                row=dict(question=question,answer=answer.get('text'),status=answer.get('status'),
                    total_seconds=time.perf_counter()-tick,timings=json.loads(metrics['timings']) if metrics else {},
                    evidence=answer.get('sources'),http_status=response.status_code,
                    errors=[json.loads(line[6:]) for line in response.text.splitlines() if line.startswith('data: ') and 'message' in json.loads(line[6:]) and 'message_id' in json.loads(line[6:])],
                    retrieval_cache='cleared each turn' if args.fresh else 'normal',
                    mode='live search' if args.live_search else 'synthetic evidence with live model')
                row['warmup'] = len(rows)==0
                rows.append(row)
                with (out/'runs.jsonl').open('a') as saved: saved.write(json.dumps(row)+'\n')
                print(question,'=>',row['answer'],row['timings'],flush=True)
    (out/'runs.jsonl').write_text(''.join(json.dumps(r)+'\n' for r in rows))
    (out/'answers.md').write_text('# Conversation replay (human quality review required)\n\n'+'\n\n'.join(f"## {r['question']}\n{r['answer']}\n\n{r['status']} — {r['total_seconds']:.3f}s" for r in rows))
    print('Results:',out.resolve())

if __name__=='__main__':asyncio.run(main())
