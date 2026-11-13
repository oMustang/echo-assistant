import httpx
from im.providers import search


async def test_empty_blocked_engines_retry_same_query_on_bing(monkeypatch):
    monkeypatch.setenv('IM_SEARCH_ENGINE','auto')
    original=httpx.AsyncClient
    requests=[]
    async def target(url):return '93.184.216.34'
    async def handler(request):
        requests.append(request)
        if request.url.params.get('engines')=='bing':
            return httpx.Response(200,json={'results':[{'title':'Seattle brewery','url':'https://example.com/seattle-brewery','content':'Seattle brewery opening hours'}]})
        return httpx.Response(200,json={'results':[],'unresponsive_engines':[['duckduckgo','CAPTCHA']]})
    monkeypatch.setattr(search,'public_target',target)
    monkeypatch.setattr(search.httpx,'AsyncClient',lambda **kw:original(transport=httpx.MockTransport(handler),**kw))
    results=await search.Search().discover('Seattle brewery')
    assert results[0]['title']=='Seattle brewery'
    assert len(requests)==2
    assert requests[0].url.params['q']==requests[1].url.params['q']
    assert requests[1].url.params['engines']=='bing'


async def test_selected_engine_failure_does_not_gamble_on_other_engines(monkeypatch):
    import pytest
    from im.providers import retrieval_v2
    monkeypatch.setenv('IM_SEARCH_ENGINE','brave')
    monkeypatch.setattr(retrieval_v2,'COOLDOWNS',{})
    monkeypatch.setattr(retrieval_v2,'NEXT_REQUEST',0)
    original=httpx.AsyncClient;requests=[]
    async def handler(request):
        requests.append(request)
        return httpx.Response(200,json={'results':[],'unresponsive_engines':[['brave','too many requests']]})
    monkeypatch.setattr(search.httpx,'AsyncClient',lambda **kw:original(transport=httpx.MockTransport(handler),**kw))
    with pytest.raises(retrieval_v2.RetrievalUnavailable):await search.Search().discover('random museum admission')
    assert len(requests)==1 and requests[0].url.params['engines']=='brave'
