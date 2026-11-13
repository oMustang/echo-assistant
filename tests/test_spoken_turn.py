import json
import pytest
from im.providers.base import Event
from im.providers.search_policy import answer_turn


async def test_search_off_speaks_before_terminal_but_auto_waits():
    class Streaming(Model):
        async def stream(self, model, messages, settings, tools=None):
            self.calls.append((list(messages), dict(settings), tools))
            yield Event(content='First sentence. ')
            yield Event(content='Second sentence.')
            yield Event(terminal=True, finish_reason='stop')
    for mode in ('off', 'auto'):
        m = Streaming()
        events = [e async for e in answer_turn(m, Search(), '', [], [], 'Tell me something', S, mode)]
        speech = [e['_speech_segment']['text'] for e in events if '_speech_segment' in e]
        assert speech == (['First sentence.', 'Second sentence.'] if mode == 'off' else ['First sentence. Second sentence.'])
        if mode == 'off':
            first = next(i for i, e in enumerate(events) if '_speech_segment' in e)
            second_text = next(i for i, e in enumerate(events) if 'Second sentence.' in str(e.get('message', '')))
            assert first < second_text


def test_sentence_speech_decimal_title_and_single_reaction():
    from im.providers.spoken_turn import SentenceSpeech
    speech = SentenceSpeech()
    assert speech.feed(Event(content='Dr. ')) == []
    assert speech.feed(Event(content='Jones paid 3.')) == []
    first = speech.feed(Event(content='14 dollars. ', delivery='laugh'))
    assert first == [dict(text='Dr. Jones paid 3.14 dollars.', kind='answer', delivery='laugh')]
    assert speech.feed(Event(content='That is all.', terminal=True, delivery='laugh'))[0]['delivery'] == 'amused'


async def test_stable_search_candidate_keeps_system_and_still_disables_tools(monkeypatch):
    monkeypatch.setenv('IM_STABLE_SEARCH_PROMPT', '1')
    m = Model(call())
    _ = [e async for e in answer_turn(m, Search(), 'My personality', [], [], 'Find pottery classes', S, 'auto')]
    assert len(m.calls) == 2
    assert m.calls[0][0][0] == m.calls[1][0][0]
    assert 'My personality' in m.calls[1][0][0]['content']
    assert m.calls[1][2] is None
    assert '_tools' not in m.calls[1][1]
    assert m.calls[1][0][-1]['role'] == 'tool'


async def test_structured_search_keeps_declarations_and_only_emits_answer():
    class Structured(Model):
        capabilities = {'native_tools', 'structured_answer'}
        async def stream(self, model, messages, settings, tools=None):
            self.calls.append((list(messages), dict(settings), tools))
            if len(self.calls) == 1:
                yield Event(terminal=True, finish_reason='tool_calls', tool_calls=call())
            else:
                for part in ['{"delivery":"warm",', '"text":"Blue sounds good."}']:
                    yield Event(content=part)
                yield Event(terminal=True, finish_reason='stop', usage={'cached_tokens':1500})
    m = Structured()
    events = [e async for e in answer_turn(m, Search(), 'My personality', [], [], 'Find classes', S, 'auto')]
    assert m.calls[0][0][0] == m.calls[1][0][0]
    assert m.calls[0][2] == m.calls[1][2] and m.calls[1][2]
    assert m.calls[1][1]['_tool_choice'] == 'none'
    assert m.calls[1][1]['_response_format']['type'] == 'json_schema'
    assert ''.join(e.get('message', {}).get('content', '') for e in events) == 'Blue sounds good.'
    answer = [e['_speech_segment'] for e in events if e.get('_speech_segment', {}).get('kind') == 'answer']
    assert answer == [dict(text='Blue sounds good.', kind='answer', delivery='warm')]
    assert events[-1]['usage']['cached_tokens'] == 1500


@pytest.mark.parametrize('payload,reason', [
    ('{"delivery":"warm","text":"web_search(foo)"}', 'stop'),
    ('{"delivery":"warm","text":"Hello"}', 'length'),
    ('{"delivery":"unknown","text":"Hello"}', 'stop'),
    ('{"delivery":"warm","text":""}', 'stop'),
    ('not json', 'stop'),
])
async def test_invalid_structured_answer_never_reaches_speech(payload, reason):
    from im.providers.spoken_turn import structured_answer_stream
    class Invalid:
        async def stream(self, *args, **kwargs):
            yield Event(content=payload)
            yield Event(terminal=True, finish_reason=reason)
    events = []
    with pytest.raises(ValueError):
        async for event in structured_answer_stream(Invalid(), [], S, []):
            events.append(event)
    assert events == []


async def test_saved_search_exchange_is_reused_without_rewriting_or_ui_leak(tmp_path):
    from im.app import create_app
    from test_app import client_for, new, chat
    class Structured(Model):
        capabilities = {'native_tools', 'structured_answer'}
        async def stream(self, model, messages, settings, tools=None):
            self.calls.append((list(messages), dict(settings), tools))
            content = ('{"delivery":"warm","text":"Admission costs twelve dollars."}'
                       if settings.get('_response_format') else 'Thanks.')
            yield Event(content=content)
            yield Event(terminal=True, finish_reason='stop')
    model = Structured()
    app = create_app(tmp_path, model, Search())
    app.state.db.run('INSERT INTO prompt_versions(text,model) VALUES(?,?)', ('Stay natural.', 'echo'))
    async with await client_for(app) as client:
        cid = await new(client)
        await chat(client, cid, text='Search for museum admission', search_mode='auto')
        saved = app.state.db.messages(cid, include_native=True)[-1]
        assert saved['status'] == 'complete'
        exchange = saved['model_exchange']
        assert exchange[:2] == model.calls[0][0][-2:]
        assert json.loads(exchange[-1]['content'])['text'] == saved['text']
        public = (await client.get('/api/conversations/'+cid)).json()
        assert all('model_exchange' not in m for m in public['messages'])
        await chat(client, cid, text='Nice job.', search_mode='auto')
        replayed = model.calls[-1][0]
        start = next(i for i, m in enumerate(replayed) if m.get('tool_calls'))
        assert replayed[start:start+3] == exchange
        assert 'Previously retrieved evidence' not in str(replayed)
        assert app.state.db.messages(cid)[-1]['text'] == 'Thanks.'


def test_short_complete_lookup_and_navigation_cleanup():
    from im.providers.spoken_turn import explicit_query
    from im.evidence import clean_navigation
    assert explicit_query('Do a search for Stable Ronaldo') == 'Stable Ronaldo'
    assert explicit_query('Search for that number') is None
    source = 'Share on Facebook\nAdult admission $12; children $6.\nView source\nReturn window 21 days\n| Age | Price |'
    assert clean_navigation(source) == 'Adult admission $12; children $6.\nReturn window 21 days\n| Age | Price |'


@pytest.mark.parametrize('mode', ['auto', 'off'])
async def test_fragmented_direct_envelope_is_private_and_original_is_preserved(mode):
    wire = '{"delivery": "warm", "text": "Anytime."}'
    class Wrapped(Model):
        capabilities = {'native_tools', 'structured_answer'}
        async def stream(self, model, messages, settings, tools=None):
            self.calls.append((list(messages), dict(settings), tools))
            for char in wire:
                yield Event(content=char)
            yield Event(terminal=True, finish_reason='stop')
    m = Wrapped()
    events = [e async for e in answer_turn(m, Search(), '', [], [], 'Thanks.', S, mode)]
    assert len(m.calls) == 1
    assert ''.join(e.get('message', {}).get('content', '') for e in events) == 'Anytime.'
    speech = [e['_speech_segment'] for e in events if e.get('_speech_segment', {}).get('kind') == 'answer']
    assert speech == [dict(text='Anytime.', kind='answer', delivery='warm')]
    assert next(e['_model_exchange'] for e in events if '_model_exchange' in e) == [dict(role='assistant', content=wire)]


@pytest.mark.parametrize('wire', ['{"delivery":"warm","text":', '{"delivery":"invalid","text":"Hello"}', '{"delivery":"warm","text":"web_search(foo)"}'])
async def test_broken_direct_control_envelope_never_leaks(wire):
    from im.providers.spoken_turn import normalized_direct_stream
    class Broken:
        async def stream(self, *args, **kwargs):
            yield Event(content=wire)
            yield Event(terminal=True, finish_reason='stop')
    visible = []
    with pytest.raises(ValueError):
        async for event in normalized_direct_stream(Broken(), [], S, None, []):
            visible.append(event.content)
    assert not any(visible)


async def test_plain_direct_text_still_streams_without_waiting():
    from im.providers.spoken_turn import normalized_direct_stream
    class Plain:
        async def stream(self, *args, **kwargs):
            yield Event(content='Hello. ')
            yield Event(content='How are you?')
            yield Event(terminal=True, finish_reason='stop')
    stream = normalized_direct_stream(Plain(), [], S, None, [])
    assert (await anext(stream)).content == 'Hello. '
    assert (await anext(stream)).content == 'How are you?'
    assert (await anext(stream)).terminal

S = dict(model='echo',num_ctx=4096,max_tokens=512)
class Model:
    capabilities={'native_tools'}
    def __init__(self,call=None):self.calls=[];self.call=call
    async def fit_context(self,m,s):return m,{}
    async def stream(self,model,m,s,tools=None):
        self.calls.append((list(m),dict(s),tools))
        if len(self.calls)==1 and self.call:
            yield Event(terminal=True,finish_reason='tool_calls',tool_calls=self.call)
        else:
            yield Event(content='Blue sounds good.')
            yield Event(terminal=True,finish_reason='stop')
class Search:
    def __init__(self):self.queries=[]
    async def discover(self,q):
        self.queries.append(q)
        return [dict(number=1,title='Fixture',url='https://example.com',excerpt='A relevant fact.',retrieved='fixture',snippet_only=True)]
    async def enrich(self,s,q):return [dict(x,snippet_only=False) for x in s]

def call(name='web_search'):
    return [dict(id='call-1',type='function',function=dict(name=name,arguments=json.dumps({'query':'Lisbon pottery classes'})))]

async def test_direct_turn_has_one_generation_and_streams_content():
    m=Model();r=Search()
    events=[e async for e in answer_turn(m,r,'short',[],[],'A preference?',S,'auto')]
    assert len(m.calls)==1 and not r.queries
    assert any(e.get('message',{}).get('content')=='Blue sounds good.' for e in events)
    assert events[-1]['done']

async def test_search_continuation_has_matching_tool_id_and_no_third_call():
    m=Model(call());r=Search()
    events=[e async for e in answer_turn(m,r,'short',[],[],'Find classes',S,'auto')]
    assert len(m.calls)==2 and r.queries==['Lisbon pottery classes']
    messages,options,tools=m.calls[-1]
    assert messages[-1]['role']=='tool' and messages[-1]['tool_call_id']=='call-1'
    assert messages[-2]['tool_calls'][0]['id']=='call-1'
    assert options['_tool_choice']=='none' and tools is None
    assert '_tools' not in options
    assert 'After a completed lookup, answer the original question' in messages[0]['content']
    assert messages[0] == m.calls[0][0][0]
    assert 'A relevant fact.' in messages[-1]['content']

@pytest.mark.parametrize('calls',[call('shell'),call()+call()])
async def test_invalid_calls_cannot_execute(calls):
    r=Search()
    with pytest.raises(ValueError):
        _=[e async for e in answer_turn(Model(calls),r,'',[],[],'request',S,'auto')]
    assert not r.queries

async def test_off_prohibits_tool_execution():
    m=Model(call());r=Search()
    with pytest.raises(ValueError):
        _=[e async for e in answer_turn(m,r,'',[],[],'request',S,'off')]
    assert not r.queries and m.calls[0][2] is None

async def test_budget_never_retires_current_tool_exchange():
    from im.providers.llamacpp import LlamaCpp
    m=LlamaCpp()
    async def render(messages):return '',list(range(5000 if len(messages)>4 else 100))
    m.render_tokens=render
    messages=[{'role':'system','content':'rules'},{'role':'user','content':'old'},
              {'role':'assistant','content':'old answer'},{'role':'user','content':'current'},
              {'role':'assistant','content':None,'tool_calls':call()},
              {'role':'tool','content':'evidence','tool_call_id':'call-1'}]
    fitted,_=await m.fit_context(messages,S)
    assert fitted==[messages[0]]+messages[3:]

async def test_search_progress_precedes_retrieval_and_metrics_include_both_requests():
    m=Model(call());r=Search()
    gen=answer_turn(m,r,'',[],[],'Find classes',S,'auto')
    events=[]
    async for e in gen:
        events.append(e)
        if e.get('_speech_segment',{}).get('kind')=='search': assert not r.queries
    records=[e['_status']['inference_requests'] for e in events if 'inference_requests' in e.get('_status',{})]
    assert len(records[-1])==2

async def test_snippet_only_results_do_not_become_page_evidence():
    class Snippets(Search):
        async def enrich(self,s,q):return s
    events=[e async for e in answer_turn(Model(call()),Snippets(),'',[],[],'query',S,'auto')]
    assert any(e.get('_sources')==[] for e in events)
    assert any(e.get('_status',{}).get('search_state')=='no_evidence' for e in events)

async def test_custom_intro_is_used_and_sentences_arrive_before_finish():
    class Streaming(Model):
        async def stream(self,model,m,s,tools=None):
            self.calls.append((list(m),dict(s),tools))
            if len(self.calls)==1:
                yield Event(content='I’ll look for pottery classes.')
                yield Event(terminal=True,finish_reason='tool_calls',tool_calls=call())
            else:
                yield Event(content='Here is a class. ')
                yield Event(content='It meets Saturday.')
                yield Event(terminal=True,finish_reason='stop')
    m=Streaming(); events=[]
    async for e in answer_turn(m,Search(),'',[],[],'Find a class',S,'auto'):
        events.append(e)
    segments=[e['_speech_segment'] for e in events if '_speech_segment' in e]
    assert segments[0]['text']=='Let me check.'
    assert [s['text'] for s in segments[1:]]==['Here is a class.','It meets Saturday.']
    assert next(i for i,e in enumerate(events) if e.get('_speech_segment',{}).get('text')=='Here is a class.') < next(i for i,e in enumerate(events) if e.get('done'))

async def test_native_current_user_format_matches_historical_user_format():
    m=Model()
    history=[dict(role='user',text='Previous question'),dict(role='assistant',text='Previous answer',status='complete')]
    _=[e async for e in answer_turn(m,Search(),'',[],history,'Current question',S,'auto')]
    messages=m.calls[0][0]
    assert messages[1]['content']=='Previous question'
    assert messages[-1]['content']=='Current question'

@pytest.mark.parametrize('searching', [False, True])
async def test_app_speech_segments_complete_and_remain_in_next_turn_history(tmp_path, searching):
    from im.app import create_app
    from test_app import client_for, new, chat, frames
    model = Model(call() if searching else None)
    retrieval = Search()
    app = create_app(tmp_path, model, retrieval)
    app.state.db.run('INSERT INTO prompt_versions(text,model) VALUES(?,?)', ('Keep a natural voice.', 'echo'))
    async with await client_for(app) as client:
        cid = await new(client)
        response = await chat(client, cid, text='Find pottery classes' if searching else 'What color?', search_mode='auto')
        events = frames(response)
        assert not [e for e in events if e.get('event') == 'error']
        assert events[-1]['status'] == 'complete'
        segments = [e for e in events if 'segment_id' in e]
        assert [e['kind'] for e in segments] == (['search', 'answer'] if searching else ['answer'])
        assert retrieval.queries == (['Lisbon pottery classes'] if searching else [])
        messages = app.state.db.messages(cid)
        assert messages[-1]['status'] == 'complete'
        assert messages[-1]['text'] == 'Blue sounds good.'
        await chat(client, cid, text='Which color was that?', search_mode='auto')
        assert any(m['role'] == 'assistant' and m['content'].startswith('Blue sounds good.') for m in model.calls[-1][0])

@pytest.mark.parametrize('text', ['tool=calls', 'tool_calls: {"function": "web_search"}', '<tool_call>danger</tool_call>', 'to=functions tool'])
async def test_protocol_is_never_enqueued_for_speech(text):
    class Leak(Model):
        async def stream(self,*args,**kwargs):
            yield Event(content=text)
            yield Event(terminal=True,finish_reason='stop')
    events=[]
    with pytest.raises(ValueError, match='tool protocol'):
        async for e in answer_turn(Leak(),Search(),'',[],[],'question',S,'auto'): events.append(e)
    assert not any('_speech_segment' in e for e in events)

async def test_acknowledgment_precedes_tool_completion_and_is_once_only():
    class Early(Model):
        async def stream(self,*args,**kwargs):
            self.calls.append(args)
            if len(self.calls)==1:
                yield Event(tool_started=True)
                yield Event(terminal=True,finish_reason='tool_calls',tool_calls=call())
            else:
                yield Event(content='A useful answer.')
                yield Event(terminal=True,finish_reason='stop')
    model=Early();gen=answer_turn(model,Search(),'',[],[],'question',S,'auto');events=[]
    async for e in gen:
        events.append(e)
        if e.get('_speech_segment',{}).get('kind')=='search':
            assert e['_speech_segment']['text']=='Let me check.'
            assert not any('inference_requests' in x.get('_status',{}) for x in events)
    assert len([e for e in events if e.get('_speech_segment',{}).get('kind')=='search'])==1

@pytest.mark.parametrize('text,query', [
    ('Can you do a search for good denim stores in Seattle?', 'good denim stores in Seattle'),
    ('Would you please look up Mount Rainier elevation?', 'Mount Rainier elevation'),
    ('Could you search for that?', None),
    ('Can you search for my previous address?', None),
    ('Can you do a search for good denim stores but first say hello?', None),
])
def test_polite_complete_queries_keep_reference_and_private_guards(text, query):
    from im.providers.spoken_turn import explicit_query
    assert explicit_query(text) == query


async def test_complete_polite_lookup_skips_model_tool_routing():
    m = Model(); r = Search()
    events = [e async for e in answer_turn(m, r, '', [], [],
        'Can you do a search for pottery classes in Lisbon?', S, 'auto')]
    assert r.queries == ['pottery classes in Lisbon']
    assert len(m.calls) == 1 and m.calls[0][1]['_tool_choice'] == 'none'
    assert m.calls[0][2] is None and '_tools' not in m.calls[0][1]
    messages = m.calls[0][0]
    assert messages[-1]['role'] == 'tool' and messages[-1]['tool_call_id'] == 'app_lookup'
    assert json.loads(messages[-2]['tool_calls'][0]['function']['arguments'])['query'] == r.queries[0]
    assert events[-1]['done']


async def test_network_failure_has_truthful_trace_and_no_verified_sources():
    import httpx
    class Offline(Search):
        trace = {'state':'requesting'}
        async def discover(self, q):
            raise httpx.ConnectError('private transport details')
    r = Offline()
    events = [e async for e in answer_turn(Model(), r, '', [], [],
        'Can you look up pottery classes in Lisbon?', S, 'auto')]
    assert r.trace == {'state':'provider_unavailable', 'error_type':'ConnectError'}
    assert any(e.get('_status', {}).get('search_state') == 'provider_unavailable' for e in events)
    assert any('_warning' in e for e in events)
    assert any(e.get('_sources') == [] for e in events)
    assert 'private transport details' not in json.dumps(events)
