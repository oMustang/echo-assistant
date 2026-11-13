"""Paired live discovery/evidence strategies; no answer model or cached answers."""
import asyncio,json,time,argparse,os
from pathlib import Path
from im.providers.search import Search
ROOT=Path('benchmark-results/search-rebuild-20261112')
DEVELOPMENT=['Portland Japanese Garden adult admission price','Seattle Aquarium Tuesday opening hours','Mount St Helens elevation USGS','Library of Congress visitor hours Sunday','Washington state Discover Pass annual price','National Air and Space Museum admission ticket price','Powells City of Books Portland address','coffee shop in Ravenna Seattle','repair violin in Tacoma Washington','National Portrait Gallery London Monday opening hours','Golden Gate Bridge main span length','Royal Botanic Gardens Kew last entry time']
HOLDOUT=['Seattle ferry Bainbridge Island bicycle passenger fare','Museum of Science Boston children ticket prices','Mount Fuji official summit elevation','Vancouver Public Library central Sunday hours','Olympic National Park motorcycle entrance fee','National Gallery of Art Washington admission cost','Elliott Bay Book Company Seattle address','bakery in Phinney Ridge Seattle','shoe repair in Bellevue Washington','British Museum Friday closing time','Tower Bridge bascule span length','Denver Botanic Gardens last admission time']
async def main():
 p=argparse.ArgumentParser();p.add_argument('--holdout',action='store_true');p.add_argument('--limit',type=int,default=12);p.add_argument('--pause',type=float,default=5);a=p.parse_args();queries=(HOLDOUT if a.holdout else DEVELOPMENT)[:a.limit]
 run_id=str(time.time_ns())
 os.environ['IM_SEARCH_ENGINE']='brave'
 for i,q in enumerate(queries):
  if i:await asyncio.sleep(a.pause)
  for design in (['web','source'] if i%2==0 else ['source','web']):
   os.environ['IM_SEARCH_DESIGN']=design;r=Search();tick=time.perf_counter()
   try:
    sources=await r.discover(q); sources=await r.enrich(sources,q)
    row=dict(split='holdout' if a.holdout else 'development',query=q,design=design,seconds=time.perf_counter()-tick,sources=sources,trace=r.trace)
   except Exception as e:row=dict(query=q,design=design,error=str(e),seconds=time.perf_counter()-tick,trace=getattr(r,'trace',{}))
   row.update(run_id=run_id,split='holdout' if a.holdout else 'development')
   with (ROOT/'retrieval-comparison.jsonl').open('a') as f:f.write(json.dumps(row)+'\n')
   print(design,q,round(row['seconds'],2),sum(not s.get('snippet_only',True) for s in row.get('sources',[])),row.get('error',''),flush=True)
asyncio.run(main())
