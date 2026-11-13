import httpx
import pytest
from im.providers.search import Search

async def test_brave_transmits_only_query_and_account_auth(monkeypatch):
    import im.providers.search as module
    seen=[]
    async def handler(request):
        seen.append(request)
        return httpx.Response(200,json={'web':{'results':[{'url':'https://example.org/ceramics','title':'Lunar ceramics supplier','description':'Lunar ceramic bearings available.'}]}})
    original=httpx.AsyncClient
    monkeypatch.setenv('IM_SEARCH_PROVIDER','brave')
    monkeypatch.setenv('BRAVE_SEARCH_API_KEY','test-secret')
    monkeypatch.setattr(module.httpx,'AsyncClient',lambda **kwargs:original(transport=httpx.MockTransport(handler),**kwargs))
    async def allowed(url): return '93.184.216.34'
    monkeypatch.setattr(module,'public_target',allowed)
    result=await Search().discover('lunar ceramic bearings')
    assert result and result[0]['snippet_only']
    assert seen[0].url.params['q']=='lunar ceramic bearings'
    assert seen[0].headers['X-Subscription-Token']=='test-secret'
    assert not seen[0].content
    assert set(seen[0].url.params)=={'q','count','search_lang','country'}

async def test_brave_missing_key_does_not_fallback_silently(monkeypatch):
    monkeypatch.setenv('IM_SEARCH_PROVIDER','brave')
    monkeypatch.delenv('BRAVE_SEARCH_API_KEY',raising=False)
    with pytest.raises(ValueError,match='configured locally'): await Search().discover('lunar ceramic bearings')
