import httpx
from im.providers import search


async def test_empty_blocked_engines_retry_same_query_on_bing(monkeypatch):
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
