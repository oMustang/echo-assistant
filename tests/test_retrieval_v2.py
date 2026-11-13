import asyncio,time
import pytest
from im.providers import retrieval_v2 as v2
from im.providers.search import Search

async def test_deadline_keeps_completed_pages(monkeypatch):
    monkeypatch.setenv('IM_SEARCH_DESIGN','web')
    p=Search();p.retrieval_started=time.monotonic()-5.8;p.trace={'fetches':[]}
    async def read(url):
        if url.endswith('slow'): await asyncio.sleep(10)
        return 'Official admission: adults $28, children $12.'
    monkeypatch.setattr(v2,'read_page',read)
    sources=[dict(url='https://example.org/'+x,number=i+1,title=x,excerpt='snippet',snippet_only=True) for i,x in enumerate(['fast','slow'])]
    result=await p.enrich(sources,'admission')
    assert result[0]['snippet_only'] is False
    assert result[1]['page_error']=='RetrievalDeadline'
    assert p.trace['readable']==1

async def test_source_strategy_uses_independent_index(monkeypatch):
    from im.providers import source_index
    monkeypatch.setenv('IM_SEARCH_DESIGN','source');p=Search();queries=[]
    async def resolve(q,trace):
        queries.append(q)
        return [dict(number=1,url='https://meridianmuseum.org/',title='Meridian Museum',excerpt='',snippet_only=True)]
    monkeypatch.setattr(source_index,'discover',resolve)
    result=await p.discover('Meridian Museum hours')
    assert queries==['Meridian Museum hours']
    assert result[0]['url']=='https://meridianmuseum.org/'

async def test_cooldown_makes_no_network_request(monkeypatch):
    p=Search();p.trace={'requests':[]};v2.COOLDOWNS['test-engine']=time.monotonic()+100
    with pytest.raises(v2.RetrievalUnavailable):await v2.request(p,'random question','test-engine')
    assert p.trace['state']=='engine_cooldown'
    del v2.COOLDOWNS['test-engine']


def test_selected_units_preserve_price_tiers_and_distinctive_location():
    from im.retrieval_evidence import select
    s=[dict(number=1,title='Museum admission',url='https://example.org',snippet_only=False,excerpt='Admission\n| Adults | $31 |\n| Children 6–15 | $12 |\n\nFood court\nThe food court is open at noon.')]
    selected=select(s,'Museum admission for children')
    assert '| Children 6–15 | $12 |' in selected[0]['input_excerpt']
    assert '| Adults | $31 |' in selected[0]['input_excerpt']
    assert selected[0]['excerpt']==s[0]['excerpt']


def test_preselected_spans_are_not_reranked_into_different_facts():
    from im.context import build_context
    s=dict(number=1,title='Official fees',url='https://example.org',snippet_only=False,excerpt='irrelevant navigation',evidence_selected=True,input_excerpt='Children age6–15: $12. Adults: $31.')
    _,kept,_=build_context('',[],[],'child admission',[s],4096,128,compact=True,evidence_budget=900)
    assert kept[0]['input_excerpt']==s['input_excerpt']

async def test_legacy_reader_rejects_placeholder_guides_and_preserves_named_entries(monkeypatch):
    import im.providers.search as search
    monkeypatch.delenv('IM_SEARCH_DESIGN',raising=False)
    p=Search()
    async def read(url):
        if url.endswith('template'):
            return 'Best city shops\nRestaurant A\nRestaurant B\nRestaurant C\nFind the best city shops here.'
        return 'Recommended workshops\n\nCedar House\nThis is a recommended workshop with repairs and classes in the requested city.\n\nAddress\n17 Willow Road, Harbor District.'
    monkeypatch.setattr(search,'read_page',read)
    sources=[dict(number=i+1,url='https://example.org/'+name,title='City recommendations',excerpt='snippet',snippet_only=True) for i,name in enumerate(['template','guide'])]
    selected=await p.enrich(sources,'best recommended city workshops')
    assert selected[0]['page_error']=='TemplatePlaceholderContent'
    assert selected[0]['snippet_only'] is True
    assert selected[1]['snippet_only'] is False
    assert 'Cedar House' in selected[1]['input_excerpt']
    assert '17 Willow Road' in selected[1]['excerpt']
    assert selected[1]['evidence_selected']
