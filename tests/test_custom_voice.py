import json
import httpx
import pytest
from im.app import create_app
from im.voice import QWEN_DESIGN, DESIGNED_VOICES


async def test_custom_profiles_round_trip_and_presets_rejected_for_designer(tmp_path):
    app=create_app(tmp_path)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app),base_url='http://testserver') as c:
        settings=(await c.get('/api/settings')).json()
        for voice in DESIGNED_VOICES:
            settings.update(tts_model=QWEN_DESIGN,voice=voice)
            response=await c.put('/api/settings',json=settings)
            assert response.status_code==200 and response.json()['voice']==voice
        settings['voice']='Serena'
        assert (await c.put('/api/settings',json=settings)).status_code==422


async def test_api_health_describes_selected_provider_without_query_or_docker(monkeypatch,tmp_path):
    from im.providers.search import Search
    monkeypatch.setenv('IM_SEARCH_PROVIDER','parallel')
    retrieval=Search();app=create_app(tmp_path,search=retrieval)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app),base_url='http://testserver') as c:
        response=(await c.get('/api/health')).json()['search']
        assert response['provider']=='parallel' and response['state']=='configured'
        retrieval.trace={'state':'quota_exhausted'}
        assert (await c.get('/api/health')).json()['search']['state']=='unavailable'
