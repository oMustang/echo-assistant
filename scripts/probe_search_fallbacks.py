"""Probe local SearXNG optional upstreams without modifying configuration."""
import httpx,json,time
from pathlib import Path
rows=[]
with httpx.Client(base_url='http://127.0.0.1:8888',trust_env=False,timeout=8) as c:
 config=c.get('/config').json();names={e['name'] for e in config['engines']}
 for q in ('Blue Owl Workshop Seattle address','2011 BMW 328i oil specification'):
  for engine in ('bing','qwant','mojeek','startpage'):
   if engine not in names:continue
   tick=time.perf_counter()
   try:
    r=c.get('/search',params={'q':q,'format':'json','engines':engine});r.raise_for_status();d=r.json()
    row=dict(query=q,requested_engine=engine,seconds=time.perf_counter()-tick,count=len(d.get('results',[])),errors=d.get('unresponsive_engines'),results=[{k:s.get(k) for k in ('title','url','content','engine','engines')} for s in d.get('results',[])[:4]])
   except Exception as e:row=dict(query=q,requested_engine=engine,seconds=time.perf_counter()-tick,error=str(e))
   rows.append(row);print(engine,row.get('count'),row['seconds'],row.get('errors'),flush=True)
Path('benchmark-results/searxng-fallback-probe-20261110.json').write_text(json.dumps(rows,indent=2))
