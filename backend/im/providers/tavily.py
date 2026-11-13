"""Explicitly selected, free keyless evaluation; no generated hosted answer."""
import asyncio,time
from datetime import datetime,timezone
import httpx
from .search import public_target

class TavilyLimit(ValueError):
    pass

async def discover(provider,query):
    provider.trace=dict(provider='tavily-keyless',query=query,requests=[],state='requesting')
    if getattr(provider,'tavily_blocked',False):
        provider.trace['state']='quota_exhausted'
        raise TavilyLimit('Tavily keyless evaluation limit reached; no automatic retry or paid fallback.')
    if getattr(provider,'trial_limit',None) is not None and getattr(provider,'trial_requests',0)>=provider.trial_limit:
        provider.trace['state']='evaluation_budget_exhausted'
        raise TavilyLimit('Local evaluation request budget reached.')
    provider.trial_requests=getattr(provider,'trial_requests',0)+1
    tick=time.perf_counter()
    async with httpx.AsyncClient(timeout=5.5,trust_env=False) as c:
        response=await c.post('https://api.tavily.com/search',headers={'X-Tavily-Access-Mode':'keyless'},json=dict(query=query,max_results=3,search_depth='basic',include_answer=False,include_raw_content='markdown',auto_parameters=False))
    provider.trace['requests'].append(dict(status=response.status_code,seconds=time.perf_counter()-tick))
    if response.status_code!=200:
        provider.trace['state']='quota_exhausted' if response.status_code==429 else 'provider_unavailable'
        if response.status_code==429:provider.tavily_blocked=True
        raise TavilyLimit('Tavily evaluation returned HTTP %s; no retry or paid fallback.' % response.status_code)
    data=response.json();provider.trace['api_response_seconds']=data.get('response_time')
    async def source(item):
        url=item.get('url','')
        try:
            async with asyncio.timeout(.5):await public_target(url)
        except (OSError,ValueError,TimeoutError):return None
        raw=item.get('raw_content')
        # Snippets may guide discovery, never masquerade as full-page reading.
        full=isinstance(raw,str) and bool(raw.strip())
        from ..retrieval_evidence import clean_markdown
        return dict(selection_text=clean_markdown(raw[:100000]) if full else '',url=url,title=str(item.get('title',''))[:240],excerpt=(raw if full else str(item.get('content','')))[:100000],snippet_only=not full,retrieved=datetime.now(timezone.utc).isoformat(),evidence_kind='api_extracted_page' if full else 'snippet',api_excerpt=str(item.get('content',''))[:5000])
    sources=[s for s in await asyncio.gather(*(source(i) for i in data.get('results',[])[:3])) if s]
    provider.last_sources=sources
    provider.trace.update(state='readable_evidence' if any(not s['snippet_only'] for s in sources) else 'no_full_page_evidence',seconds=time.perf_counter()-tick)
    return [s|dict(number=i+1) for i,s in enumerate(sources)]
