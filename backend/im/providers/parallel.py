"""Opt-in Parallel search: keyless MCP or explicitly configured direct API.

Only public search queries leave the app. No history, hosted answer, paid
fallback, identity rotation, or automatic retry after a provider limit.
"""
import asyncio, json, os, time, uuid
from datetime import datetime, timezone
import httpx
from .search import public_target

MCP_URL = 'https://search.parallel.ai/mcp'
API_URL = 'https://api.parallel.ai/v1/search'


class ParallelUnavailable(ValueError):
    pass


def rpc_result(response):
    response.raise_for_status()
    if response.headers.get('content-type','').startswith('text/event-stream'):
        events=[];parts=[]
        for line in response.text.splitlines()+['']:
            if line.startswith('data:'):parts.append(line[5:].lstrip())
            elif not line and parts:events.append(json.loads('\n'.join(parts)));parts=[]
        item=next((x for x in reversed(events) if 'result' in x or 'error' in x),{})
    else:item=response.json()
    if 'error' in item:raise ParallelUnavailable('Parallel MCP error: '+str(item['error'].get('message','request failed')))
    return item.get('result',{})


async def discover(provider, query):
    direct=provider.provider=='parallel-api'
    provider.trace=dict(provider='parallel-api' if direct else 'parallel-mcp-keyless',query=query,requests=[],state='requesting')
    if getattr(provider,'parallel_blocked',False):
        provider.trace['state']='quota_exhausted'
        raise ParallelUnavailable('Parallel reached its rate limit; no automatic retry or paid fallback.')
    key=os.environ.get('PARALLEL_API_KEY') if direct else None
    if direct and not key:
        provider.trace['state']='configuration_required'
        raise ParallelUnavailable('Parallel direct API needs PARALLEL_API_KEY configured locally. Keyless MCP remains a separate option.')
    provider.parallel_session=getattr(provider,'parallel_session',None) or uuid.uuid4().hex
    provider.parallel_request=getattr(provider,'parallel_request',0)+1
    tick=time.perf_counter()
    async with httpx.AsyncClient(timeout=8,trust_env=False) as client:
        if direct:
            mode=os.environ.get('IM_PARALLEL_MODE','fast')
            if mode not in ('fast','turbo'):raise ParallelUnavailable('IM_PARALLEL_MODE must be fast or turbo.')
            response=await client.post(API_URL,headers={'x-api-key':key},json={'search_queries':[query],'mode':mode,'advanced_settings':{'max_results':3}})
            provider.trace['mode']=mode
        else:
            # The public endpoint supports stateless Streamable HTTP tool calls.
            # One session identity persists across this Search instance's requests.
            response=await client.post(MCP_URL,headers={'Accept':'application/json, text/event-stream'},json={'jsonrpc':'2.0','id':provider.parallel_request,'method':'tools/call','params':{'name':'web_search','arguments':{'objective':'Find directly relevant factual evidence for this lookup, with source URLs and the supporting page passages.','search_queries':[query],'session_id':provider.parallel_session}}})
    provider.trace['requests'].append(dict(status=response.status_code,seconds=time.perf_counter()-tick))
    if response.status_code!=200:
        provider.trace['state']='quota_exhausted' if response.status_code==429 else 'provider_unavailable'
        if response.status_code==429:provider.parallel_blocked=True
        raise ParallelUnavailable('Parallel returned HTTP %s; no retry or alternate billing route.'%response.status_code)
    if direct:data=response.json()
    else:
        result=rpc_result(response)
        if result.get('isError'):
            detail=' '.join(b.get('text','') for b in result.get('content',[]) if isinstance(b,dict)).lower()
            limited=any(s in detail for s in ('rate limit','too many requests','quota','429'))
            if limited:provider.parallel_blocked=True
            provider.trace['state']='quota_exhausted' if limited else 'provider_unavailable'
            raise ParallelUnavailable('Parallel search tool reported an error.')
        data=result.get('structuredContent')
        if not data:
            blocks=[b.get('text','') for b in result.get('content',[]) if b.get('type')=='text']
            try:data=json.loads('\n'.join(blocks))
            except (ValueError,TypeError):raise ParallelUnavailable('Parallel returned an unreadable search response.') from None
    provider.trace.update(search_id=data.get('search_id'),warnings=data.get('warnings'))
    async def source(item):
        url=item.get('url','')
        try:
            async with asyncio.timeout(.5):await public_target(url)
        except (OSError,ValueError,TimeoutError):return None
        excerpts=[p for p in item.get('excerpts',[]) if isinstance(p,str) and p.strip()]
        if not excerpts:return None
        from ..retrieval_evidence import clean_markdown
        # Some extracted pages use escaped newlines inside their text fields.
        passages='\n\n'.join(p.replace('\\n','\n') for p in excerpts)[:30000]
        return dict(url=url,title=str(item.get('title') or '')[:240],excerpt=passages,selection_text=clean_markdown(passages),snippet_only=False,evidence_kind='api_page_excerpts',retrieved=datetime.now(timezone.utc).isoformat(),publish_date=item.get('publish_date'))
    sources=[s for s in await asyncio.gather(*(source(i) for i in data.get('results',[])[:3])) if s]
    provider.trace.update(state='readable_evidence' if sources else 'no_page_excerpts',seconds=time.perf_counter()-tick)
    return [s|dict(number=i+1) for i,s in enumerate(sources)]
