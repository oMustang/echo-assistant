"""Offline source-selection audit. No network calls or answer fixtures in runtime."""
import json,re,html
from pathlib import Path
from im.retrieval_evidence import select
ROOT=Path('benchmark-results/tavily-evaluation-20261112')
def clean(text):
 text=re.sub(r'!\[[^\]]*\]\((?:[^()]|\([^()]*\))*\)','',text)
 text=re.sub(r'\[([^\]]+)\]\((?:[^()]|\([^()]*\))*\)',r'\1',text)
 text=re.sub(r'<[^>]+>','',text)
 return html.unescape(text)
rows=[]
for line in (ROOT/'runs.jsonl').read_text().splitlines():
 r=json.loads(line)
 if not r.get('sources'):continue
 sources=r['sources'];q=r['metrics'].get('query') or r.get('trace',{}).get('query') or r['question']
 for frame in r['events'].split('\n\n'):
  if frame.startswith('event: sources\n'):
   sources=json.loads(frame.split('data: ',1)[1]).get('sources',sources)
 old=sources;normalized=[s|dict(excerpt=clean(s['excerpt'])) for s in sources];new=select(normalized,q)
 rows.append(dict(index=r['index'],question=q,answer=r['answer'],old=[dict(url=s['url'],span=s.get('input_excerpt','')) for s in old],cleaned=[dict(url=s['url'],span=s.get('input_excerpt','')) for s in new]))
(ROOT/'source-audit.json').write_text(json.dumps(rows,indent=2))
for r in rows:
 if r['index'] in [1,3,5,6]:
  print('CASE',r['index'])
  for s in r['cleaned']:print(s['url'],s['span'][:600])
