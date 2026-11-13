import asyncio
import json
import pytest

from im.providers.base import Event
from im.providers.intent import decide
from im.providers.search_policy import answer_turn

SETTINGS = dict(model='echo', num_ctx=4096, max_tokens=512, search_context_policy='compact')


class Planner:
    capabilities = {'structured_intent'}

    def __init__(self, plan, finish='stop'):
        self.plan, self.finish, self.calls = plan, finish, []

    async def stream(self, model, messages, settings):
        self.calls.append((messages, settings))
        if '_response_format' in settings:
            yield Event(content=json.dumps(self.plan))
            yield Event(terminal=True, finish_reason=self.finish)
        else:
            yield Event(content='A short spoken answer.')
            yield Event(terminal=True, finish_reason='stop')


class Search:
    def __init__(self): self.queries = []
    async def discover(self, query):
        self.queries.append(query)
        return [dict(number=1, title='Public information', url='https://example.com',
                     excerpt='Relevant public information.', retrieved='fixture', snippet_only=True)]
    async def enrich(self, sources, query): return sources


async def test_native_path_uses_semantic_query_not_keyword_router():
    model = Planner(dict(action='search', query='Lisbon ceramics workshops weekends'))
    search = Search()
    events = [e async for e in answer_turn(model, search, 'Be Echo.', [], [],
        'Somewhere in Lisbon I could learn pottery on weekends?', SETTINGS, 'auto')]
    assert search.queries == ['Lisbon ceramics workshops weekends']
    assert len(model.calls) == 2
    assert '_response_format' not in model.calls[-1][1]
    assert any(e.get('_status', {}).get('route_reason') == 'semantic search' for e in events)
    assert not any('action' in e.get('message', {}).get('content', '') for e in events)


async def test_structured_planner_receives_ordered_recent_dialogue_without_archive():
    history = []
    for i in range(6):
        history.extend([dict(role='user', text=f'topic {i}', context_packet='PRIVATE_ARCHIVE'),
                        dict(role='assistant', text=f'reply {i}', status='complete', sources=['UNTRUSTED_PAGE'])])
    model = Planner(dict(action='clarify', query=''))
    result = await decide(model, history, 'What about the other one?', SETTINGS, 'auto')
    sent = model.calls[0][0]
    assert [m['content'] for m in sent[1:-1]] == [m['text'] for m in history[-8:]]
    assert 'PRIVATE_ARCHIVE' not in str(sent) and 'UNTRUSTED_PAGE' not in str(sent)
    assert not result.web and result.reason == 'semantic clarify'


@pytest.mark.parametrize('plan,finish', [
    ({'action':'search','query':''}, 'stop'),
    ({'action':'answer','query':'unrequested lookup'}, 'stop'),
    ({'action':'shell','query':'anything'}, 'stop'),
    ({'action':'search','query':'valid query'}, 'length'),
    ({'action':'search','query':'valid query','extra':True}, 'stop'),
])
async def test_invalid_or_truncated_plan_never_searches(plan, finish):
    search = Search()
    with pytest.raises(ValueError):
        _ = [e async for e in answer_turn(Planner(plan, finish), search, '', [], [],
             'a request', SETTINGS, 'auto')]
    assert not search.queries


async def test_no_search_for_direct_answer_or_clarification_and_off_skips_planner():
    for action in ('answer', 'clarify'):
        model = Planner(dict(action=action, query=''))
        search = Search()
        events = [e async for e in answer_turn(model, search, '', [], [],
            'Explain what a search engine does', SETTINGS, 'auto')]
        assert not search.queries
        if action == 'clarify':
            assert 'Ask one short question' in model.calls[-1][0][-1]['content']
    model = Planner(None)
    assert not (await decide(model, [], 'any request', SETTINGS, 'off')).web
    assert model.calls == []


async def test_planning_cancellation_propagates():
    class Cancelled(Planner):
        async def stream(self, *args):
            raise asyncio.CancelledError()
            yield
    with pytest.raises(asyncio.CancelledError):
        await decide(Cancelled(None), [], 'a request', SETTINGS, 'auto')


async def test_llamacpp_sends_schema_to_server():
    import httpx
    from im.providers.llamacpp import LlamaCpp
    captured = []
    async def respond(request):
        captured.append(json.loads(request.content))
        return httpx.Response(200, text='data: {"choices":[{"finish_reason":"stop"}]}\n\n')
    schema = {'type':'json_schema','json_schema':{'name':'intent','schema':{'type':'object'}}}
    model = LlamaCpp(transport=httpx.MockTransport(respond))
    _ = [e async for e in model.stream('echo', [], dict(SETTINGS, _response_format=schema))]
    assert captured[0]['response_format'] == schema


async def test_interrupted_reply_cannot_erase_new_topic():
    from im.context import build_context
    recent = [dict(role='user', text='Tell me about an old topic.'),
              dict(role='assistant', text='Old answer.', status='complete'),
              dict(role='user', text='Now find violin lessons in Prague.'),
              dict(role='assistant', text='Unfinished unrelated text', status='interrupted')]
    model = Planner(dict(action='search', query='Prague violin lessons'))
    await decide(model, recent, 'Try that again.', SETTINGS, 'auto')
    sent = str(model.calls[0][0])
    assert 'Now find violin lessons in Prague.' in sent
    assert 'Unfinished unrelated text' not in sent
    messages, _, _ = build_context('', [], recent, 'Try that again.', [], 4096, 512, compact=True)
    assert messages[-2] == dict(role='user', content='Now find violin lessons in Prague.')


async def test_native_budget_preserves_unanswered_latest_request_when_it_fits():
    from im.providers.llamacpp import LlamaCpp
    model = LlamaCpp()
    async def render(messages):
        return 'rendered', list(range(100))
    model.render_tokens = render
    messages = [dict(role='system', content='style'), dict(role='user', content='unanswered request'),
                dict(role='user', content='retry')]
    fitted, _ = await model.fit_context(messages, SETTINGS)
    assert fitted == messages
