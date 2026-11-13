"""Inspectable retrieval experiments: broad web versus source-directed discovery.
Coverage is a lexical diagnostic, never a truth or entailment certificate.
"""
import asyncio,time,os
from urllib.parse import urlsplit
import httpx
from .search import SEARCH,rank_results,public_target,read_page,terms

COOLDOWNS = {}
NEXT_REQUEST = 0.0

class RetrievalUnavailable(ValueError):
    pass

async def request(provider,query,engine):
    if COOLDOWNS.get(engine,0)>time.monotonic():
        provider.trace['state']='engine_cooldown'
        raise RetrievalUnavailable('Search engine is cooling down after throttling or access failure.')
    global NEXT_REQUEST
    now=time.monotonic();delay=max(0,NEXT_REQUEST-now);NEXT_REQUEST=max(now,NEXT_REQUEST)+1.1
    if delay:await asyncio.sleep(delay)
    async with httpx.AsyncClient(base_url=SEARCH,trust_env=False,timeout=3) as client:
        response=await client.get('/search',params=dict(q=query,format='json',engines=engine,language='en-US'))
        response.raise_for_status(); payload=response.json()
    provider.trace['requests'].append(dict(query=query,engine=engine,errors=payload.get('unresponsive_engines',[]),count=len(payload.get('results',[]))))
    raw=payload.get('results',[])
    errors=payload.get('unresponsive_engines',[])
    if not raw and errors:
        COOLDOWNS[engine]=time.monotonic()+180
        provider.trace['state']='engine_unavailable'
        raise RetrievalUnavailable('Search engine returned an access or rate-limit failure, not an empty search.')
    return raw

async def discover(provider,query):
    provider.retrieval_started=time.monotonic()
    provider.trace=dict(version=2,design=provider.design,query=query,requests=[],fetches=[])
    if provider.design=='source':
        from .source_index import discover as discover_sources
        async with asyncio.timeout(4):
            result=await discover_sources(query,provider.trace)
        provider.trace['discovery_seconds']=time.monotonic()-provider.retrieval_started
        return result
    engine=os.environ.get('IM_SEARCH_ENGINE','brave')
    raw=await request(provider,query,engine)
    candidates=rank_results(raw,query)[:10]
    async def validate(source):
        try:
            async with asyncio.timeout(.7):await public_target(source['url'])
            return source
        except (OSError,ValueError,TimeoutError):return None
    checked=await asyncio.gather(*(validate(s) for s in candidates))
    results=[];hosts={}
    for s in checked:
        if not s:continue
        host=urlsplit(s['url']).hostname
        if hosts.get(host,0)>=2:continue
        hosts[host]=hosts.get(host,0)+1
        results.append(s|dict(number=len(results)+1))
        if len(results)>=6:break
    provider.trace['discovery_seconds']=time.monotonic()-provider.retrieval_started
    return results

async def enrich(provider,sources,query):
    started=getattr(provider,'retrieval_started',time.monotonic())
    provider.trace=getattr(provider,'trace',dict(fetches=[]))
    async def fetch(source):
        if source.get('evidence_kind')=='encyclopedia_intro':return source
        t=time.monotonic()
        try:
            document=await read_page(source['url'],include_links=True) if provider.design=='source' else await read_page(source['url'])
            text=document['text'] if isinstance(document,dict) else document
            # Preserve the complete extracted document. Budget once downstream,
            # instead of running two destructive passage-selection stages.
            overlap=sorted(terms(query)&terms(text))
            result=source|dict(excerpt=text,snippet_only=False,evidence_kind='full_page',lexical_matches=overlap)
            if isinstance(document,dict):result['reader_links']=document['links']
        except Exception as e:
            result=source|dict(page_error=type(e).__name__)
            if isinstance(e,httpx.HTTPStatusError):result['page_status']=e.response.status_code
        provider.trace['fetches'].append(dict(url=source['url'],seconds=time.monotonic()-t,error=result.get('page_error'),http_status=result.get('page_status')))
        return result
    tasks=[asyncio.create_task(fetch(s)) for s in sources]
    try:
        done,pending=await asyncio.wait(tasks,timeout=max(.05,6-(time.monotonic()-started))) if tasks else (set(),set())
        for task in pending:task.cancel()
        await asyncio.gather(*pending,return_exceptions=True)
        completed={r['url']:r for task in done if not task.cancelled() for r in [task.result()]}
        result=[completed.get(s['url'],s|dict(page_error='RetrievalDeadline')) for s in sources]
        if provider.design=='source' and time.monotonic()-started<5.5:
            links=[]
            for source in result:
                wanted=terms(query)-terms(source['title'])
                for link in source.get('reader_links',[]):
                    score=len(wanted&terms(link['label']+' '+urlsplit(link['url']).path))
                    if score:links.append((score,link,source))
            tasks2=[];seen={s['url'] for s in result}
            for _,link,parent in sorted(links,key=lambda x:x[0],reverse=True):
                if link['url'] in seen:continue
                seen.add(link['url'])
                tasks2.append(asyncio.create_task(fetch(dict(number=len(result)+len(tasks2)+1,url=link['url'],title=parent['title']+' — '+link['label'],excerpt='',snippet_only=True,retrieved=parent['retrieved']))))
                if len(tasks2)>=2:break
            try:
                if tasks2:
                    done2,pending2=await asyncio.wait(tasks2,timeout=max(.05,6-(time.monotonic()-started)))
                    result.extend(task.result() for task in done2 if not task.cancelled())
                    for task in pending2:task.cancel()
            finally:
                for task in tasks2:
                    if not task.done():task.cancel()
                await asyncio.gather(*tasks2,return_exceptions=True)
        readable=[s for s in result if not s.get('snippet_only',True)]
        provider.trace.update(state='readable_evidence' if readable else 'unreadable_results' if sources else 'no_results',readable=len(readable),seconds=time.monotonic()-started)
        from ..retrieval_evidence import select
        return select(result,query)
    finally:
        for task in tasks:
            if not task.done():task.cancel()
        await asyncio.gather(*tasks,return_exceptions=True)
