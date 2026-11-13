"""Isolated compatible MLX comparison. No app configuration or model promotion."""
import json,statistics,time
from pathlib import Path
import mlx.core as mx
from mlx_lm import load,stream_generate
from mlx_lm.sample_utils import make_sampler
from benchmark_runtime_candidate import QUESTIONS

ROOT=Path('benchmark-results/runtime-search-20261113')
def main():
 snapshot=json.loads((ROOT/'mlx-snapshot.json').read_text());tick=time.perf_counter()
 model,tokenizer=load(snapshot['path']);load_seconds=time.perf_counter()-tick
 print('Weights loaded',load_seconds,flush=True);rows=[]
 for i,question in enumerate(QUESTIONS):
  messages=[dict(role='system',content='You are a concise conversational assistant. Answer directly, without hidden reasoning or lists.'),dict(role='user',content=question)]
  prompt=tokenizer.apply_chat_template(messages,tokenize=False,add_generation_prompt=True,enable_thinking=False)
  mx.random.seed(42);tick=time.perf_counter();first=None;text='';last=None
  for item in stream_generate(model,tokenizer,prompt=prompt,max_tokens=96,sampler=make_sampler(0),max_kv_size=4096):
   if item.text and first is None:first=time.perf_counter()-tick
   text+=item.text;last=item
  row=dict(index=i,warmup=i==0,question=question,answer=text,first_text_seconds=first,total_seconds=time.perf_counter()-tick,prompt_tokens=last.prompt_tokens,output_tokens=last.generation_tokens,prompt_tps=last.prompt_tps,generation_tps=last.generation_tps,peak_memory_gb=last.peak_memory)
  rows.append(row);print(json.dumps(row),flush=True)
  result=dict(runtime='plain-mlx-lm-0.32.2',model='mlx-community/Qwen3.8-27B-4bit',revision=snapshot['revision'],load_seconds=load_seconds,cache='fresh request KV cache per turn; warm weights',context_limit=4096,rows=rows)
  (ROOT/'mlx-baseline.json').write_text(json.dumps(result,indent=2))
 active=rows[1:];result['summary']={k+'_median':statistics.median(r[k] for r in active) for k in ['first_text_seconds','total_seconds','prompt_tps','generation_tps']}
 (ROOT/'mlx-baseline.json').write_text(json.dumps(result,indent=2));print('SUMMARY',json.dumps(result['summary']),flush=True)
if __name__=='__main__':main()
