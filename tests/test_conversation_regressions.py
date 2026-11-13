import pytest
from im.retrieval_router import route
from im.context import build_context


@pytest.mark.parametrize('text', [
    'Why didnt you do the search the first time?',
    'Why could you only get snippets?',
    'Any ideas for a fix in the code?',
    'The word search should not cause a lookup',
    'Search is broken',
    'Can you explain the search feature?',
])
def test_discussing_search_does_not_search(text):
    assert not route(text, [], 'auto').web


@pytest.mark.parametrize('text', ['Any rain?', 'Check', 'Then run it', 'Try again'])
def test_weather_followups_resolve_public_task(text):
    history = [dict(role='user', text='Can you see what the weather will be tomorrow in Seattle?'),
               dict(role='assistant', text="I can't run searches", status='complete'),
               dict(role='user', text='Any rain?')]
    decision = route(text, history, 'auto')
    assert decision.web and 'Seattle' in decision.query and 'precipitation' in decision.query
    assert "can't" not in decision.query
    assert not route(text, history, 'off').web


def test_first_course_specific_question_and_explicit_rain_search():
    assert route('Im playing West Seattle golf course tomorrow. Whats the longest hole?', [], 'auto').web
    assert route('See if its raining in Seattle tomorrow', [], 'auto').web
    assert route('Will it rain tomorrow in Seattle?', [], 'auto').web
    assert not route('Check', [], 'auto').web


def test_forced_search_still_overrides_discussion():
    assert route('Why did the search fail?', [], 'always').web


def test_full_history_cannot_starve_current_evidence():
    history = []
    for i in range(30):
        history.extend([dict(role='user', text='old discussion '*20),
                        dict(role='assistant', text='old reply '*20, status='complete')])
    source = dict(number=1, title='Synthetic store', url='https://example.com/store',
                  excerpt='The synthetic store is Cedar Denim.', retrieved='fixture', snippet_only=True)
    messages, sources, budget = build_context('Be concise. '*100, [], history,
        'Find the store', [source], 4096, 512)
    assert sources and 'Cedar Denim' in messages[-1]['content']
    assert budget['omitted_turns'] > 0


def test_retry_does_not_resurrect_lookup_after_topic_change():
    history = [dict(role='user', text='Check Seattle weather for tomorrow'),
               dict(role='user', text='What characteristics would you like for your robot head?')]
    assert not route('Check', history, 'auto').web


async def test_turn_timings_survive_reopening_and_deleted_with_message(tmp_path):
    import json
    from im.app import create_app
    from test_app import FakeOllama,FakeSearch,client_for,new,chat,frames
    app=create_app(tmp_path,FakeOllama(),FakeSearch())
    async with await client_for(app) as client:
        cid=await new(client)
        response=await chat(client,cid)
        mid=frames(response)[-1]['message_id']
        row=app.state.db.one('SELECT timings FROM turn_metrics WHERE message_id=?',(mid,))
        metrics=json.loads(row['timings'])
        assert metrics['total_seconds'] >= metrics['local_memory_seconds']
        assert 'route_reason' in metrics and 'search_state' in metrics
        await client.delete('/api/conversations/'+cid)
        assert not app.state.db.rows('SELECT * FROM turn_metrics')


def test_latest_denim_request_wins_over_old_sourced_golf_entity():
    source=dict(title='West Seattle Golf Course',excerpt='West Seattle Golf Course',url='https://example.com/golf')
    history=[dict(role='user',text='What is the longest hole at West Seattle Golf Course?'),
             dict(role='assistant',text='West Seattle Golf Course hole 9',sources=[source],status='complete'),
             dict(role='user',text='Can you find a salvage denim store in Seattle?'),
             dict(role='assistant',text='No results',sources=[],status='complete')]
    assert route(history[-2]['text'],history[:2],'auto').web
    decision=route('Okay, search for it.',history,'auto')
    assert decision.web and 'selvedge denim' in decision.query
    assert 'Golf' not in decision.query


async def test_recent_mode_does_not_recall_incidental_old_chat(tmp_path):
    from im.app import create_app
    from test_app import FakeOllama,FakeSearch,client_for,new,chat
    model=FakeOllama();app=create_app(tmp_path,model,FakeSearch())
    async with await client_for(app) as client:
        cid=await new(client)
        await chat(client,cid,text='my incidental item is OLD_TRANSIENT_TOKEN')
        for i in range(9):await chat(client,cid,text=f'new topic number {i}')
        await chat(client,cid,text='what was my incidental item?')
        assert 'OLD_TRANSIENT_TOKEN' not in str(model.calls[-1][1])
        assert not app.state.db.rows('SELECT * FROM saved_memories')
        assert len(model.calls[-1][1]) <= 16
