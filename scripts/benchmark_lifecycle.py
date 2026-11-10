"""Isolated current-model load/unload diagnostic; no settings or model edits."""
import asyncio, json, sys
from pathlib import Path
import httpx
from benchmark_latency import snapshot
from im.config import OLLAMA


async def run(out):
    out = Path(out); metadata = json.loads((out/'metadata.json').read_text())
    model = metadata['model']; results = []
    async with httpx.AsyncClient(base_url=OLLAMA, trust_env=False, timeout=180) as client:
        async def sample(stage):
            r = await client.get('/api/ps'); r.raise_for_status()
            results.append({'stage':stage,'loaded':r.json(),'memory':await asyncio.to_thread(snapshot)})
            (out/'lifecycle.json').write_text(json.dumps(results,indent=2))
        await sample('after_long_conversation')
        await asyncio.sleep(10)
        await sample('idle_10_seconds')
        r = await client.post('/api/generate',json={'model':model,'keep_alive':0}); r.raise_for_status()
        for _ in range(10):
            await asyncio.sleep(1)
            r = await client.get('/api/ps'); r.raise_for_status()
            if not r.json().get('models'): break
        await sample('unloaded_baseline')
        r = await client.post('/api/generate',json={'model':model,'keep_alive':'5m','options':{'num_ctx':4096}});r.raise_for_status()
        results.append({'stage':'load_only_response','telemetry':r.json()})
        await sample('loaded_no_answer')
        r = await client.post('/api/chat',json={'model':model,'stream':False,'think':False,'messages':[{'role':'user','content':'Say hello briefly.'}],'options':{'num_ctx':4096,'num_predict':512,'temperature':0,'seed':42}});r.raise_for_status()
        results.append({'stage':'first_answer','response':r.json()})
        await sample('after_first_answer')
    print(out/'lifecycle.json')

if __name__=='__main__': asyncio.run(run(sys.argv[1]))
