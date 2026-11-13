import pytest
from im.app import create_app
from im.memory import Memory
from test_app import FakeOllama,FakeSearch,client_for,new,chat

async def test_memory_scope_recall_and_deletion(tmp_path):
    model=FakeOllama();app=create_app(tmp_path,model,FakeSearch())
    async with await client_for(app) as c:
        first=await new(c)
        await chat(c,first,text='my car is a 2010 BMW 328i')
        db=app.state.db; memory=Memory(db)
        assert memory.retrieve('my car',first)
        other=await new(c)
        assert not memory.retrieve('my car',other)
        await chat(c,first,text='remember that my car is a 2010 BMW 328i')
        assert memory.retrieve('my car',other)
        assert len((await c.get('/api/memory')).json())==1
        item=(await c.get('/api/memory')).json()[0]
        await c.delete('/api/memory/'+item['id'])
        assert not memory.retrieve('my car',other)
        assert '328i' not in (tmp_path/'memory/saved.md').read_text()
        assert not db.rows('SELECT * FROM message_context')
        await c.delete('/api/conversations/'+first)
        assert not memory.retrieve('my car',first)
        assert not db.rows('SELECT * FROM recall_fts')

async def test_rollover_retrieves_early_user_fact_never_assistant_claim(tmp_path):
    from test_app import uid
    app=create_app(tmp_path,FakeOllama(),FakeSearch());db=app.state.db
    cid=uid();db.run('INSERT INTO conversations(id,title) VALUES(?,?)',(cid,'test'))
    for i in range(100):
        for role,text in [('user','my car is a BMW 328i' if i==0 else 'ordinary greeting '+str(i)),('assistant','the invented brewery is Pigeon')]:
            db.run('INSERT INTO messages(id,conversation_id,role,text,status,turn_id) VALUES(?,?,?,?,?,?)',(uid(),cid,role,text,'complete',str(i)))
    m=Memory(db)
    assert '328i' in m.retrieve('my car',cid)[0]['text']
    assert not m.retrieve('Pigeon brewery',cid)

async def test_100_turn_session_budgets_and_early_recall(tmp_path):
    from test_app import frames
    from im.context import estimate
    model=FakeOllama();app=create_app(tmp_path,model,FakeSearch())
    app.state.db.save_settings({'recall_mode':'archive'})  # Explicit legacy archive control.
    async with await client_for(app) as c:
        cid=await new(c)
        await chat(c,cid,text='my car is a 2010 BMW 328i')
        for i in range(100):
            r=await chat(c,cid,text=('ordinary discussion of daily events '*15)+str(i))
            assert frames(r)[-1]['status']=='complete'
            assert sum(estimate(x['content']) for x in model.calls[-1][1])<=3072
        await chat(c,cid,text='what car do I have?')
        assert '328i' in model.calls[-1][1][-1]['content']
