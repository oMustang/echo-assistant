import json
from im.providers.base import Event
from im.providers.search_policy import answer_turn
from test_spoken_turn import Model,Search,S

async def test_recovery_happens_only_when_grounded_model_requests_it(monkeypatch):
    monkeypatch.setenv('IM_SEARCH_RECOVERY','bounded')
    class Recover(Model):
        async def stream(self,model,m,s,tools=None):
            self.calls.append((list(m),dict(s),tools))
            if len(self.calls)==1:
                yield Event(terminal=True,finish_reason='tool_calls',tool_calls=[dict(id='r1',type='function',function=dict(name='web_search',arguments=json.dumps(dict(query='Meridian museum official child admission'))))])
            else:
                yield Event(content='Children pay twelve dollars.')
                yield Event(terminal=True,finish_reason='stop')
    m=Recover();r=Search();events=[e async for e in answer_turn(m,r,'',[],[],'Search for Meridian museum admission',S,'auto')]
    assert len(m.calls)==2 and len(r.queries)==2
    assert m.calls[-1][1]['_tool_choice']=='none'
    assert m.calls[-1][0][-1]['role']=='tool' and m.calls[-1][0][-1]['tool_call_id']=='r1'
    assert sum(e.get('_speech_segment',{}).get('kind')=='search' for e in events)==1

async def test_successful_first_answer_does_not_add_another_generation(monkeypatch):
    monkeypatch.setenv('IM_SEARCH_RECOVERY','bounded');m=Model();r=Search()
    events=[e async for e in answer_turn(m,r,'',[],[],'Search for Meridian museum admission',S,'auto')]
    assert len(m.calls)==1 and len(r.queries)==1
    assert events[-1]['done']
