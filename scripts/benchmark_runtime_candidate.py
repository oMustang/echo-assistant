"""Repeatable local runtime comparison; warm-up excluded, raw evidence retained."""
import argparse, asyncio, json, platform, statistics, time
from pathlib import Path

QUESTIONS = [
    'Say hello in one short sentence.',
    'Explain why a metal spoon feels colder than a wooden spoon in the same room. Use one sentence.',
    'I finally finished building the shelf. Give a brief, natural conversational response.',
    'Describe how a bicycle gear changes the effort needed to pedal uphill, in two short sentences.',
    'What is the difference between a reflection and a shadow? Keep it brief.',
    'I am making a little desk robot. Suggest one practical feature in one sentence.',
    'Explain why a wet towel cools as it dries. Use two short sentences.',
]

async def run(args):
    import httpx
    rows=[]
    async with httpx.AsyncClient(base_url=args.url,timeout=180,trust_env=False) as client:
        for i,question in enumerate(QUESTIONS):
            tick=time.perf_counter();first=None;text='';usage={};timings={};reasoning=''
            payload=dict(model=args.model,messages=[dict(role='system',content='You are a concise conversational assistant. Answer directly, without hidden reasoning or lists.'),dict(role='user',content=question)],temperature=0,seed=42,max_tokens=96,stream=True,stream_options={'include_usage':True},chat_template_kwargs={'enable_thinking':False},reasoning_effort='none',cache_prompt=True)
            async with client.stream('POST','/v1/chat/completions',json=payload) as response:
                response.raise_for_status()
                async for line in response.aiter_lines():
                    if not line.startswith('data: '):continue
                    raw=line[6:]
                    if raw=='[DONE]':break
                    item=json.loads(raw)
                    if item.get('error'):raise RuntimeError(item['error'])
                    usage.update(item.get('usage') or {});timings.update(item.get('timings') or {})
                    for choice in item.get('choices',[]):
                        delta=choice.get('delta',{})
                        chunk=delta.get('content') or ''
                        if chunk and first is None:first=time.perf_counter()-tick
                        text+=chunk;reasoning+=delta.get('reasoning_content') or ''
            elapsed=time.perf_counter()-tick
            count=usage.get('completion_tokens',0)
            observed=(count-1)/(elapsed-first) if first is not None and elapsed>first and count>1 else None
            row=dict(index=i,warmup=i==0,question=question,answer=text,reasoning=reasoning,first_text_seconds=first,total_seconds=elapsed,observed_decode_tps=observed,usage=usage,timings=timings)
            rows.append(row);print(json.dumps(row),flush=True)
            args.output.write_text(json.dumps(dict(runtime=args.label,url=args.url,model=args.model,platform=platform.platform(),rows=rows),indent=2))
    active=rows[1:]
    summary=dict(first_text_median=statistics.median(r['first_text_seconds'] for r in active),total_median=statistics.median(r['total_seconds'] for r in active))
    for field in ('prompt_per_second','predicted_per_second'):
        vals=[r['timings'][field] for r in active if r['timings'].get(field)]
        if vals:summary[field+'_median']=statistics.median(vals)
    vals=[r['observed_decode_tps'] for r in active if r['observed_decode_tps']]
    if vals:summary['observed_decode_tps_median']=statistics.median(vals)
    result=json.loads(args.output.read_text());result['summary']=summary;args.output.write_text(json.dumps(result,indent=2));print('SUMMARY',json.dumps(summary),flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--url',default='http://127.0.0.1:8081');p.add_argument('--model',default='echo');p.add_argument('--label',default='original-llamacpp');p.add_argument('--output',type=Path,required=True)
    asyncio.run(run(p.parse_args()))
