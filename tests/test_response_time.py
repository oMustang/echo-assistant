import json
import pytest
from im.evidence import deduplicate
from im.context import relevant_excerpt
from test_spoken_turn import Model,Search,S,call
from im.providers.search_policy import answer_turn

@pytest.mark.parametrize('utterance', [
    'Do a search to see the new river observatory',
    'Where could I buy a replacement lens nearby?',
])
async def test_every_request_uses_model_generated_tool_query(utterance):
    # Deliberately different from the input: dispatch must obey the model call,
    # never a parsed command, fixture lookup or memorized query.
    m=Model(call());r=Search();events=[]
    async for e in answer_turn(m,r,'',[],[],utterance,S,'auto'):
        events.append(e)
    assert len(m.calls)==2
    assert m.calls[0][0][-1]['content']==utterance
    assert r.queries==['Lisbon pottery classes']
    records=[e['_status']['inference_requests'] for e in events if 'inference_requests' in e.get('_status',{})]
    assert [r['purpose'] for r in records[-1]]==['answer_or_tool','grounded_answer']

def test_evidence_dedup_preserves_conflicting_values_and_qualifications():
    text='The deal is $1.3 billion. The deal is $1.3 billion. The deal was $1.1 billion. Subject to approval.'
    result=deduplicate(text)
    assert result.count('$1.3 billion')==1
    assert '$1.1 billion' in result and 'Subject to approval.' in result
    excerpt=relevant_excerpt(text,'deal',900)
    assert excerpt.count('$1.3 billion')==1

async def test_relevant_prior_source_is_attributed_not_freshly_verified():
    m=Model()
    history=[dict(role='user',text='Find a store'),dict(role='assistant',status='complete',text='Try Cedar Denim',sources=[dict(number=1,title='Cedar Denim shop',excerpt='Cedar Denim sells used jeans.')])]
    _=[e async for e in answer_turn(m,Search(),'',[],history,'What about Cedar Denim inventory?',S,'auto')]
    sent=str(m.calls[0][0]);assert 'Cedar Denim sells used jeans.' in sent and 'not freshly verified' in sent


@pytest.mark.parametrize('utterance,query',[
 ('Search for lunar ceramic bearings','lunar ceramic bearings'),
 ('Please look up alpine paper workshops','alpine paper workshops'),
 ('Do a search for bagel spots in U District, Seattle.','bagel spots in U District, Seattle.'),
])
async def test_complete_explicit_request_uses_one_grounded_generation(utterance,query):
    m=Model();r=Search()
    events=[e async for e in answer_turn(m,r,'',[],[],utterance,S,'auto')]
    assert len(m.calls)==1 and r.queries==[query]
    assert 'A relevant fact.' in m.calls[0][0][-1]['content']
    # The tool result records the real application lookup; no model routing call is added.
    messages, options, tools = m.calls[0]
    assert messages[-1]['role'] == 'tool'
    assert messages[-1]['tool_call_id'] == messages[-2]['tool_calls'][0]['id']
    assert json.loads(messages[-2]['tool_calls'][0]['function']['arguments'])['query'] == query
    assert tools is None and '_tools' not in options
    assert next(i for i,e in enumerate(events) if '_speech_segment' in e) < next(i for i,e in enumerate(events) if '_sources' in e)

@pytest.mark.parametrize('text',[
 'Search for it', 'Search for that shop nearby', 'Do not search for nearby bike shops',
 'I want to add a search button', '“Search for nearby bicycle shops”',
 'Search for my medical records',
])
def test_incomplete_private_or_discussed_commands_do_not_bypass(text):
    from im.providers.spoken_turn import explicit_query
    assert explicit_query(text) is None


def test_price_rows_remain_together_through_both_evidence_selectors():
    from im.providers.search import passages
    text='Admission prices\n| Adults | $29 |\n| Children 5–17 | $21 |\n| Under 5 | Free |\nTickets are available at the desk.'
    selected=passages(text,'admission prices children')
    final=relevant_excerpt(selected,'admission prices children',300)
    assert '| Adults | $29 |' in final
    assert '| Children 5–17 | $21 |' in final
    assert '| Under 5 | Free |' in final


def test_repeated_rows_in_differently_ordered_tables_are_evidence():
    text='Publication order\n| North | 2001 |\n| South | 2002 |\nChronological order\n| South | 2002 |\n| North | 2001 |'
    result=deduplicate(text)
    assert result.count('| North | 2001 |')==2
    assert result.count('| South | 2002 |')==2
    assert result.split('Chronological order')[1].index('South') < result.split('Chronological order')[1].index('North')


@pytest.mark.parametrize('query,expected',[
 ('"Why is an aurora green?"','Why is an aurora green?'),
 ('"red wing boots"','"red wing boots"'),
 ('best "red wing" boots','best "red wing" boots'),
])
def test_only_outer_whole_question_quotes_are_relaxed(query,expected):
    from im.providers.search import unquoted_question
    assert unquoted_question(query)==expected


def test_large_ordered_table_keeps_query_row_neighbors_and_heading():
    from im.context import relevant_excerpt
    rows=['| Book %s | %s |' % (i,'x'*30) for i in range(15)]
    rows[7]='| The Copper Valley | 2007 |'
    rows[8]='| Across The River | 2008 |'
    text='Chronological story order\n'+'\n'.join(rows)
    result=relevant_excerpt(text,'What follows The Copper Valley in chronological story order?',120)
    assert 'Chronological story order' in result
    assert 'The Copper Valley' in result and 'Across The River' in result
