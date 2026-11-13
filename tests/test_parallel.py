import json
import httpx
import pytest
from im.providers.search import Search
from im.providers import parallel


def setup(monkeypatch, handler, provider='parallel'):
    original=httpx.AsyncClient
    monkeypatch.setenv('IM_SEARCH_PROVIDER',provider)
    monkeypatch.setattr(parallel.httpx,'AsyncClient',lambda **kw:original(transport=httpx.MockTransport(handler),**kw))
    async def public(url):
        if '127.0.0.1' in url:raise ValueError('private')
        return '1.1.1.1'
    monkeypatch.setattr(parallel,'public_target',public)
    return Search()


async def test_mcp_preserves_page_passages_and_session_without_fetching_again(monkeypatch):
    seen=[]
    async def handler(request):
        seen.append(request)
        data={'search_id':'search_example','results':[{'url':'https://example.org/visit','title':'Visit','excerpts':['Admission\\n\\nAdult tickets cost $13. Children enter free.']},{'url':'http://127.0.0.1/private','excerpts':['not public']} ]}
        return httpx.Response(200,json={'jsonrpc':'2.0','id':1,'result':{'content':[{'type':'text','text':json.dumps(data)}]}})
    p=setup(monkeypatch,handler)
    a=await p.discover('museum admission');b=await p.discover('museum children')
    enriched=await p.enrich(a,'museum admission')
    assert len(a)==1 and a[0]['evidence_kind']=='api_page_excerpts'
    assert '\n\nAdult' in a[0]['excerpt'] and '$13' in enriched[0]['input_excerpt']
    bodies=[json.loads(r.content)['params']['arguments'] for r in seen]
    assert bodies[0]['session_id']==bodies[1]['session_id']
    assert bodies[0]['search_queries']==['museum admission']
    assert len(seen)==2 and all('Authorization' not in r.headers and 'x-api-key' not in r.headers for r in seen)


async def test_limit_blocks_further_queries_without_retry_or_paid_fallback(monkeypatch):
    seen=[]
    async def handler(request):seen.append(request);return httpx.Response(429)
    p=setup(monkeypatch,handler)
    for q in ('one','two'):
        with pytest.raises(parallel.ParallelUnavailable):await p.discover(q)
    assert len(seen)==1 and p.trace['state']=='quota_exhausted'


async def test_direct_requires_explicit_key_and_sends_v1_mode(monkeypatch):
    seen=[]
    async def handler(request):seen.append(request);return httpx.Response(200,json={'results':[]})
    p=setup(monkeypatch,handler,'parallel-api');monkeypatch.delenv('PARALLEL_API_KEY',raising=False)
    with pytest.raises(parallel.ParallelUnavailable,match='configured locally'):await p.discover('topic')
    assert not seen
    monkeypatch.setenv('PARALLEL_API_KEY','test-only');monkeypatch.setenv('IM_PARALLEL_MODE','turbo')
    assert await p.discover('topic')==[]
    body=json.loads(seen[0].content)
    assert seen[0].url.path=='/v1/search' and body['mode']=='turbo'
    assert body['advanced_settings']['max_results']==3 and 'max_results' not in {k:v for k,v in body.items() if k!='advanced_settings'}


def test_sse_jsonrpc_and_error_envelopes():
    r=httpx.Response(200,headers={'content-type':'text/event-stream'},text='event: message\ndata: {"jsonrpc":"2.0","result":{"structuredContent":{"results":[]}}}\n\n',request=httpx.Request('POST',parallel.MCP_URL))
    assert parallel.rpc_result(r)['structuredContent']=={'results':[]}
    r=httpx.Response(200,json={'error':{'message':'denied'}},request=httpx.Request('POST',parallel.MCP_URL))
    with pytest.raises(parallel.ParallelUnavailable,match='denied'):parallel.rpc_result(r)
