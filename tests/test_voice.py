import asyncio, json, uuid
import pytest
from im.voice import DeliveryFilter, QWEN_TTS, voice_stream
from im.providers.base import Event

@pytest.mark.parametrize('style',['neutral','warm','amused','excited','serious','quiet'])
def test_delivery_header_survives_every_stream_split_without_leaking(style):
    text=f'[[voice:{style}]] Hello [literal] world.'
    for cut in range(len(text)+1):
        parser=DeliveryFilter()
        out=parser.feed(text[:cut])+parser.feed(text[cut:],final=True)
        assert out=='Hello [literal] world.'
        assert parser.style==style


def test_delivery_unknown_and_broken_cues_do_not_become_speech():
    parser=DeliveryFilter()
    assert parser.feed('[[voice:made-up]] Words.',final=True)=='Words.'
    assert parser.style=='neutral'
    with pytest.raises(ValueError,match='Incomplete'):
        DeliveryFilter().feed('[[voice:warm',final=True)
    assert DeliveryFilter().feed('[A genuine quotation]',final=True)=='[A genuine quotation]'

@pytest.mark.parametrize('tts_model',[QWEN_TTS,'mlx-community/Qwen3-TTS-12Hz-1.7B-VoiceDesign-8bit'])
async def test_voice_filter_preserves_native_tool_calls_and_usage(tts_model):
    class Model:
        async def stream(self,*args,**kwargs):
            yield Event(content='[[voice:amused]] ')
            yield Event(content='Fair enough.')
            yield Event(terminal=True,usage={'output_tokens':12},finish_reason='stop')
    events=[e async for e in voice_stream(Model(),'echo',[],{'tts_model':tts_model})]
    assert ''.join(e.content for e in events)=='Fair enough.'
    assert events[-1].delivery=='amused'
    assert events[-1].usage['output_tokens']==12

async def test_speech_lanes_allow_asr_while_tts_is_busy():
    from im.audio_worker import SpeechWorkers
    workers=SpeechWorkers(); entered=asyncio.Event(); release=asyncio.Event()
    class Lane:
        async def run(self,kind,payload):
            if kind=='tts':entered.set();await release.wait()
            return kind
    workers.tts=Lane();workers.stt=Lane()
    task=asyncio.create_task(workers.run('tts',{}));await entered.wait()
    assert await asyncio.wait_for(workers.run('stt',{}),.5)=='stt'
    release.set();assert await task=='tts'


def test_live_asr_origin_boundaries_and_session_finalization(tmp_path,monkeypatch):
    from fastapi.testclient import TestClient
    import im.app as module
    calls=[]
    class Worker:
        last_error=None
        def close(self):pass
        async def run(self,kind,payload):
            calls.append(kind)
            return {'text':{'stt_feed':'Hello','stt_end':' there.'}.get(kind,''),'cold':False}
    monkeypatch.setattr(module,'SpeechWorkers',Worker)
    app=module.create_app(tmp_path)
    with TestClient(app) as client:
        with pytest.raises(Exception):
            with client.websocket_connect('/api/listen',headers={'origin':'https://untrusted.example'}):pass
        with client.websocket_connect('/api/listen',headers={'origin':'http://localhost:8765'}) as ws:
            assert ws.receive_json()['type']=='ready'
            sid=str(uuid.uuid4());ws.send_json({'type':'start','id':sid})
            assert ws.receive_json()['id']==sid
            ws.send_bytes(b'\0'*2048)
            assert ws.receive_json()['text']=='Hello'
            ws.send_json({'type':'end'})
            result=ws.receive_json();assert result['type']=='final';assert result['text']=='Hello there.'
            ws.send_json({'type':'end'})
            assert ws.receive_json()['type']=='error'
    assert calls==['stt_warm','stt_start','stt_feed','stt_end']

async def test_interruptible_tts_cancels_at_chunk_boundary_and_keeps_warm_pool(tmp_path,monkeypatch):
    import concurrent.futures
    import im.audio_worker as audio
    monkeypatch.setattr(audio.platform,'system',lambda:'Darwin')
    monkeypatch.setattr(audio.platform,'machine',lambda:'arm64')
    class Pool:
        def __init__(self):self.pending=[]
        def submit(self,*args):
            f=concurrent.futures.Future();self.pending.append(f);return f
    worker=audio.AudioWorker(interruptible=True);pool=Pool();worker.pool=pool
    path=tmp_path/'speech.wav'
    task=asyncio.create_task(worker.run('tts',{'path':str(path)}));await asyncio.sleep(0)
    task.cancel();await asyncio.sleep(0)
    assert path.with_suffix('.cancel').exists()
    pool.pending[0].set_exception(InterruptedError('chunk boundary'))
    with pytest.raises(asyncio.CancelledError):await task
    assert worker.pool is pool
    assert not path.with_suffix('.cancel').exists()
    again=asyncio.create_task(worker.run('tts',{'path':str(path)}));await asyncio.sleep(0)
    pool.pending[1].set_result({'cold':False})
    assert (await again)['cold'] is False

@pytest.mark.parametrize('style',['laugh','sigh','pause'])
def test_restrained_emotion_is_supported_without_leaking_directions(style):
    from im.voice import DELIVERY,speech_token_budget
    p=DeliveryFilter();assert p.feed(f'[[voice:{style}]] Hello.',final=True)=='Hello.'
    assert p.style==style and style in DELIVERY
    assert speech_token_budget('Hello.',style)<100
    # This is a synthesis-code ceiling, not a20-word hard cap on written replies.
    assert speech_token_budget('word '*40)>speech_token_budget('Hello.',style)


def test_selected_source_passage_round_trips_separately_from_archived_page(tmp_path):
    from im.db import DB
    db=DB(tmp_path)
    db.run("INSERT INTO conversations(id,title) VALUES('c','test')")
    db.run("INSERT INTO messages(id,conversation_id,role,text,status,turn_id) VALUES('m','c','assistant','A supported option.','complete','t')")
    db.run("INSERT INTO sources(turn_id,message_id,number,url,title,excerpt,snippet_only,retrieved) VALUES('t','m',1,'https://example.org','Guide','Raw article introduction',0,'now')")
    db.run("INSERT INTO source_passages VALUES('m',1,'Cedar House — repairs at17WillowRoad.')")
    s=db.messages('c')[0]['sources'][0]
    assert s['excerpt']=='Raw article introduction'
    assert s['input_excerpt']=='Cedar House — repairs at17WillowRoad.'
    db.run("DELETE FROM conversations WHERE id='c'")
    assert db.rows('SELECT * FROM source_passages')==[]
