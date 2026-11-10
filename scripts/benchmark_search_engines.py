"""SearXNG engine selection experiment; does not change server config."""
import httpx,json,time
from pathlib import Path
queries=['Seattle brewery German pilsner','Blue Owl Workshop Seattle address','Seattle weather tomorrow','2011 BMW 328i oil specification','Wayfinder Beer Portland hours']
rows=[]
with httpx.Client(base_url='http://127.0.0.1:8888',trust_env=False,timeout=8) as c:
 for q in queries:
  for engines in ('','duckduckgo','brave','duckduckgo,brave'):
   t=time.perf_counter();r=c.get('/search',params=dict(q=q,format='json',categories='general',language='en-US',**({'engines':engines} if engines else {})))
   row=dict(query=q,engines=engines or 'default',seconds=time.perf_counter()-t,status=r.status_code)
   try:
    d=r.json();row.update(count=len(d.get('results',[])),errors=d.get('unresponsive_engines'),results=[{k:s.get(k) for k in ('title','url','content')} for s in d.get('results',[])[:5]])
   except Exception as e:row['error']=str(e)
   rows.append(row);print(q,engines,row['seconds'],row.get('count'),flush=True)
Path('benchmark-results/searxng-engine-experiment-20261110.json').write_text(json.dumps(rows,indent=2))
