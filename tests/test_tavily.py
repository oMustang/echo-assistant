import httpx,json,pytest
from im.providers.search import Search
from im.providers import tavily

async def test_keyless_sends_only_public_query_and_never_generates_answer(monkeypatch):
 monkeypatch.setenv('IM_SEARCH_PROVIDER','tavily');seen=[];original=httpx.AsyncClient
 async def handler(r):
  seen.append(r)
  return httpx.Response(200,json=dict(results=[dict(url='https://example.org/fees',title='Official fees',content='snippet',raw_content='Fees\nAdults $31. Children $12.')]))
 async def allowed(url):return '1.1.1.1'
 monkeypatch.setattr(tavily,'public_target',allowed)
 monkeypatch.setattr(tavily.httpx,'AsyncClient',lambda **kwargs:original(transport=httpx.MockTransport(handler),**kwargs))
 p=Search();sources=await p.discover('museum fees');s=await p.enrich(sources,'museum fees')
 body=json.loads(seen[0].content)
 assert body['include_answer'] is False and body['auto_parameters'] is False
 assert body['query']=='museum fees' and 'Authorization' not in seen[0].headers
 assert seen[0].headers['X-Tavily-Access-Mode']=='keyless'
 assert not s[0]['snippet_only'] and 'Children $12' in s[0]['excerpt']

async def test_keyless_limit_stops_session_without_paid_fallback(monkeypatch):
 monkeypatch.setenv('IM_SEARCH_PROVIDER','tavily');seen=[];original=httpx.AsyncClient
 async def handler(r):seen.append(r);return httpx.Response(429,json={'detail':'limit'})
 monkeypatch.setattr(tavily.httpx,'AsyncClient',lambda **kwargs:original(transport=httpx.MockTransport(handler),**kwargs))
 p=Search()
 for _ in range(2):
  with pytest.raises(tavily.TavilyLimit):await p.discover('different arbitrary query')
 assert len(seen)==1 and p.trace['state']=='quota_exhausted'


def test_markdown_image_filenames_do_not_become_geography_evidence():
 from im.retrieval_evidence import clean_markdown,units
 text='![Seattle Ballard shop](https://example.org/Ballard123.jpg)\n[Hours](https://example.org/hours)\n\nUniversity District\n1408 NE42nd Street\nSeattle WA98105\nOpen daily.'
 cleaned=clean_markdown(text)
 assert 'Ballard' not in cleaned and 'https://' not in cleaned
 blocks='\n'.join(units(cleaned))
 assert 'University District' in blocks and '1408 NE42nd Street' in blocks
