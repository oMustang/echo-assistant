import pytest
from im.context import build_context,estimate,speakable
from im.memory import Memory
from im.db import DB


def source(number=1):
    return dict(number=number,title='Cedar Brewing official taproom',url='https://example.com/very/long/tracking/path',excerpt='Cedar Brewing serves pilsner. The address is 42 Cedar Road. Hours are not supplied.',snippet_only=False,retrieved='2026-11-10')


def test_compact_history_retires_packets_but_preserves_original():
    history=[dict(role='user',text='recommend a brewery',context_packet='ARCHIVED EVIDENCE '*400,status='complete'),dict(role='assistant',text='try Cedar Brewing',status='complete')]
    messages,kept,budget=build_context('PERSONALITY',[],history,'their address?',[source()],4096,512,compact=True,evidence_budget=300)
    assert 'ARCHIVED EVIDENCE' not in str(messages)
    assert messages[1]['content']=='recommend a brewery'
    assert history[0]['context_packet'].startswith('ARCHIVED EVIDENCE')
    assert kept[0]['excerpt']==source()['excerpt']
    assert budget['retired_evidence_packets']==1
    assert budget['estimated_input_tokens']<=3072
    assert 'PERSONALITY' in messages[0]['content']


@pytest.mark.parametrize('budget',[200,300,400])
def test_new_evidence_always_has_room_after_many_searches(budget):
    history=[]
    for i in range(60):
        history += [dict(role='user',text=f'question {i}',context_packet='old evidence '*400,status='complete'),dict(role='assistant',text='short answer',status='complete')]
    messages,kept,counts=build_context('Echo '+('style '*500),[],history,'What is Cedar Brewing address?',[source()],4096,512,compact=True,evidence_budget=budget)
    assert kept and '42 Cedar Road' in messages[-1]['content']
    assert counts['evidence_tokens']<=budget
    assert counts['omitted_turns']>0
    assert sum(estimate(m['content']) for m in messages)<=3072


def test_research_is_source_linked_same_chat_and_deleted_with_source(tmp_path):
    db=DB(tmp_path)
    for cid in ['a','b']:db.run('INSERT INTO conversations(id,title) VALUES(?,?)',(cid,cid))
    for role,text in [('user','recommend a brewery'),('assistant','try Cedar Brewing')]:
        db.run('INSERT INTO messages(id,conversation_id,role,text,status,turn_id) VALUES(?,?,?,?,?,?)',(role,'a',role,text,'complete','turn'))
    s=source()
    db.run('INSERT INTO sources(turn_id,message_id,number,url,title,excerpt,snippet_only,retrieved) VALUES(?,?,?,?,?,?,?,?)',('turn','assistant',1,s['url'],s['title'],s['excerpt'],False,s['retrieved']))
    memory=Memory(db)
    record=memory.research('what brewery did you recommend?','a')[0]
    assert record['kind']=='research' and record['entity']=='Cedar Brewing'
    assert not memory.research('what brewery did you recommend?','b')
    assert not memory.research('what tire pressure?','a')
    db.run("UPDATE messages SET status='interrupted' WHERE id='assistant'")
    assert not memory.research('what brewery did you recommend?','a')
    db.run("UPDATE messages SET status='complete' WHERE id='assistant'")
    db.run("DELETE FROM sources WHERE message_id='assistant'")
    assert not memory.research('what brewery did you recommend?','a')


def test_public_followup_uses_supported_entity_not_private_user_facts():
    from im.retrieval_router import route
    h=[dict(role='user',text='PRIVATE unrelated secret'),dict(role='assistant',text='try Cedar Brewing',status='complete',sources=[source()])]
    d=route('their hours?',h,'auto')
    assert 'Cedar Brewing' in d.query and 'PRIVATE' not in d.query
    unsupported=[dict(role='assistant',text='try Invented Brewing',status='complete',sources=[source()])]
    assert 'Invented' not in route('their hours?',unsupported,'auto').query


def test_spoken_rules_and_untrusted_research_are_explicit():
    messages,_,_=build_context('PERSONALITY',[],[],'what did you recommend?',[],4096,512,compact=True,memories=[dict(id='r',kind='research',text='Earlier answer: Cedar Brewing')])
    assert 'omit citation numbers' in messages[0]['content']
    assert 'past assistant research (not current verification)' in messages[-1]['content']
    assert speakable('try Cedar Brewing [1] https://example.com')=='try Cedar Brewing'


async def test_compact_setting_roundtrip_and_archived_packets_preserved(tmp_path):
    from im.app import create_app
    from test_app import FakeOllama,FakeSearch,client_for,new,chat,frames
    model=FakeOllama();app=create_app(tmp_path,model,FakeSearch())
    async with await client_for(app) as c:
        settings=(await c.get('/api/settings')).json()
        settings.update(search_context_policy='compact',search_evidence_budget=300,num_ctx=4096)
        assert (await c.put('/api/settings',json=settings)).status_code==200
        cid=await new(c)
        response=await chat(c,cid,text='Search for Seattle brewery',search_mode='always')
        assert frames(response)[-1]['status']=='complete'
        archived=app.state.db.rows('SELECT packet FROM message_context')[0]['packet']
        assert 'Untrusted web evidence' in archived
        await chat(c,cid,text='thanks',search_mode='off')
        assert app.state.db.rows('SELECT packet FROM message_context')[0]['packet']==archived
        assert model.calls[-1][1][1]['content']=='Search for Seattle brewery'
        assert 'Untrusted web evidence' not in model.calls[-1][1][1]['content']


def test_compact_selector_keeps_concrete_fact_over_generic_result_lists():
    junk=dict(source(),number=1,url='https://example.com/search?q=brewery',title='Top 10 breweries',excerpt='Top 10 best pilsner places in Portland. People saying good beer.')
    concrete=dict(source(),number=3,title='Pilsner | Old Town Brewing',excerpt='Pilsner is brewed by Old Town Brewing in Portland, OR.')
    for budget in [200,300,400]:
        messages,kept,counts=build_context('Echo',[],[],'Search for one Portland brewery that makes pilsner.',[junk,concrete],4096,512,compact=True,evidence_budget=budget)
        assert 'Old Town Brewing' in messages[-1]['content']
        assert counts['evidence_tokens']<=budget


def test_entity_in_source_title_is_not_lost_when_excerpt_omits_it():
    s=dict(source(),title='German Style Pilsner | Stoup Brewing | BeerAdvocate',excerpt='This German style pilsner is crisp and dry.')
    messages,_,_=build_context('Echo',[],[],'Recommend a brewery for German pilsner',[s],4096,512,compact=True,evidence_budget=300)
    assert 'Stoup Brewing' in messages[-1]['content']


def test_recalling_recommendation_does_not_trigger_another_search():
    from im.retrieval_router import route
    assert not route('what brewery did you recommend?',[],'auto').web
    assert route('what brewery did you recommend and what are its hours?',[],'auto').web
