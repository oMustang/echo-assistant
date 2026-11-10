import asyncio
import pytest
from im.app import create_app
from im.providers.search_policy import answer_turn
from im.retrieval_router import route
from test_app import FakeOllama, FakeSearch, client_for, new, chat, frames, uid

@pytest.mark.parametrize('text,wants',[
 ('Are you awake?',False), ('why is Seattle rainy?',False),
 ('Seattle Sunday hours?',True), ('check Seattle weather',True),
 ('brewery in Seattle, see what reddit thinks',True),
 ('Can you find a good denim store near UDistrict?',True),
 ('quick Google search E ninety repairs',True),
 ('Do you know Will Cogley?',True),
 ("don't search, explain beer",False),
 ('Explain "search Seattle weather"',False),
 ('thanks',False), ('ipa is strong, suggest a gentler style',False),
])
def test_policy(text,wants):
    assert route(text,[],'auto').web == wants
    assert not route(text,[],'off').web

async def test_one_call_identical_system_across_modes(tmp_path):
    model,search=FakeOllama(),FakeSearch()
    app=create_app(tmp_path,model,search)
    async with await client_for(app) as c:
        cid=await new(c)
        for question,mode in [('hello','off'),('Seattle hours Sunday?','auto'),('thanks','auto')]:
            r=await chat(c,cid,text=question,search_mode=mode)
            assert frames(r)[-1]['status']=='complete'
        assert len(model.calls)==3 and len(search.queries)==1
        assert len(set(call[1][0]['content'] for call in model.calls))==1
        # Full prior evidence/question must stay byte-identical on next request.
        prior=model.calls[1][1][-1]
        assert prior in model.calls[2][1]
        assert 'Untrusted web evidence' in prior['content']

async def test_failure_and_reddit_constraints(tmp_path):
    model,search=FakeOllama(),FakeSearch()
    app=create_app(tmp_path,model,search)
    async with await client_for(app) as c:
        for fail,question,state in [(True,'check Seattle weather','failed'),(False,'see what reddit recommends for Seattle breweries','no_evidence')]:
            search.fail=fail
            r=await chat(c,await new(c),text=question,search_mode='auto')
            assert frames(r)[-1]['status']=='complete'
            assert 'Web retrieval status: '+state in model.calls[-1][1][-1]['content']
            assert not (await c.get('/api/conversations/'+(await new(c)))).json()['messages']
        assert search.queries[-1].startswith('site:reddit.com ')

async def test_cancel_search(tmp_path):
    model,search=FakeOllama(),FakeSearch()
    begun=asyncio.Event();stopped=asyncio.Event()
    async def blocked(q):
        begun.set()
        try: await asyncio.Event().wait()
        except asyncio.CancelledError: stopped.set(); raise
    search.discover=blocked
    app=create_app(tmp_path,model,search)
    async with await client_for(app) as c:
        tid=uid();cid=await new(c)
        task=asyncio.create_task(chat(c,cid,text='Seattle hours Sunday?',search_mode='auto',turn_id=tid))
        await asyncio.wait_for(begun.wait(),2)
        await c.post('/api/turns/'+tid+'/cancel')
        response=await asyncio.wait_for(task,2)
        assert stopped.is_set() and frames(response)[-1]['status']=='interrupted'
        assert not model.calls

async def test_4096_full_prompt_and_bounded_history():
    from test_context import pair
    from im.context import estimate
    model=FakeOllama()
    prompt='You are Echo. '+('Use natural conversation; never invent facts. '*101)
    chunks=[x async for x in answer_turn(model,FakeSearch(),prompt,[],sum((pair(i,'old '*100) for i in range(100)),[]),'Seattle hours Sunday?',{'model':'echo','num_ctx':4096,'max_tokens':512},'auto')]
    budget=next(x['_status']['context'] for x in chunks if 'context' in x.get('_status',{}))
    messages=model.calls[0][1]
    assert len(model.calls)==1 and prompt in messages[0]['content']
    assert sum(estimate(m['content']) for m in messages)<=budget['estimated_input_tokens']<=3072
    assert budget['omitted_turns']>0
    assert next(x['_sources'] for x in chunks if '_sources' in x)


def test_followup_query_uses_user_entity_not_saved_data():
    d=route('and their hours?',[{'role':'user','text':'West Seattle Golf Course'},{'role':'assistant','text':'invented place'}],'auto')
    assert 'West Seattle Golf Course' in d.query and 'invented' not in d.query

async def test_optional_page_deadline_cannot_discard_discovered_snippets(monkeypatch):
    import im.providers.search_policy as policy
    actual_timeout=asyncio.timeout
    monkeypatch.setattr(policy.asyncio,'timeout',lambda seconds:actual_timeout(.04 if seconds==6 else .03))
    class SlowPages(FakeSearch):
        async def discover(self,q):
            await asyncio.sleep(.025)
            return await super().discover(q)
        async def enrich(self,s,q):
            await asyncio.sleep(.025)
            return s
    chunks=[c async for c in answer_turn(FakeOllama(),SlowPages(),'Echo',[],[],'search Seattle hours',{'model':'echo','num_ctx':4096,'max_tokens':512},'always')]
    assert next(c['_sources'] for c in chunks if '_sources' in c)
    status=next(c['_status'] for c in chunks if 'context' in c.get('_status',{}))
    assert status['search_state']!='failed'
