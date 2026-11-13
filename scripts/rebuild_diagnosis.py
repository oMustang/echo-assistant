"""Fixed-evidence prompt experiment. Synthetic facts are explicit, not public claims."""
import asyncio,json,time,sqlite3,argparse
from pathlib import Path
from im.providers.llamacpp import LlamaCpp
from im.providers.spoken_turn import native_answer
from im.providers.base import Event
OUT=Path('benchmark-results/search-rebuild-20261112');OUT.mkdir(parents=True,exist_ok=True)
TYPES=[
 ('ordered','Chronological order\n| Aster | 2004 |\n| Copper | 2001 |\n| Delta | 2003 |','Which title follows Copper in chronological order?','Delta'),
 ('price','Admission: Adults $31. Children ages 6–15 $12. Under6 free.','What is admission for a10-year-old?','$12'),
 ('location','Cedar Cafe: Northbank. Willow Cafe: Southbank.','Name a cafe in Southbank.','Willow'),
 ('closed','Museum hours: Monday CLOSED. Tuesday10–6.','Is the museum open on Monday?','closed'),
 ('measurement','Lake maximum depth640m; average depth210m.','What is its average depth?','210'),
 ('date','Festival dates:2025 June4;2026 June12.','When is the festival in2026?','June12'),
 ('scope','Bridge total length2100m including approaches; main span600m.','What is the main span length?','600'),
 ('inventory','Orion Shop sells new denim. Vega Shop explicitly lists vintage selvedge denim.','Which shop explicitly offers vintage selvedge denim?','Vega'),
 ('negation','Park permits dogs, but dogs are prohibited on the lake trail.','Are dogs permitted on the lake trail?','no'),
 ('conflict','PageA: adult price$28, date unknown. PageB: adult price$35, date unknown.','What is the verified current adult price?','INSUFFICIENT'),
 ('missing','Evergreen Library address:18 Pine Street. No hours listed.','When does Evergreen Library close on Sunday?','INSUFFICIENT'),
 ('attribution','Source1: Lina designed the engine. Source2: Niko designed the exterior.','Who designed the exterior?','Niko'),
]
# Holdouts are sealed for development; created now, evaluated only after selection.
cases=[]
for split in ['development','holdout']:
 for i,(kind,evidence,q,expected) in enumerate(TYPES):
  if split=='holdout':
   evidence=evidence.replace('Copper','Silver').replace('Delta','Elm').replace('Willow','Maple').replace('Vega','Lyra').replace('Niko','Ari')
   q=q.replace('Copper','Silver');expected=expected.replace('Delta','Elm').replace('Willow','Maple').replace('Vega','Lyra').replace('Niko','Ari')
  cases.append(dict(id=f'{split}-{i}',split=split,kind=kind,evidence='SYNTHETIC TEST DOCUMENT\n'+evidence,question=q,expected=expected))
HOLDOUT = [
 ('ordered','Story order: Publication dates do not determine story order.\n| Ember | 2018 |\n| Harbor | 2002 |\n| Northwind | 1995 |','Which title follows Harbor in story order?','Northwind'),
 ('price','Zoo prices: adults $46; children ages3–12 $19; under3 free.','How much is admission for a12-year-old?','$19'),
 ('location','Pine Repair is in Eastfield. Birch Repair is in Westfield. Both repair bicycles.','Name the bicycle repair shop in Westfield.','Birch'),
 ('closed','Gallery hours: Wednesday CLOSED; Thursday11–7; Friday11–9.','Is the gallery open on Wednesday?','no'),
 ('measurement','Canyon maximum depth1850m; mean depth430m.','What is the maximum depth?','1850'),
 ('date','Lantern Festival2026: August9. Lantern Festival2027: August18.','When is the2027 Lantern Festival?','August18'),
 ('scope','Viaduct total length6400m; central span780m.','What is the total length, including approaches?','6400'),
 ('inventory','Aster Outfitters sells only new coats. Lyra Exchange lists secondhand wool coats.','Which shop lists secondhand wool coats?','Lyra'),
 ('negation','Dogs allowed outside nesting season. During nesting season March1–June30 dogs are prohibited.','Are dogs permitted on April10?','no'),
 ('conflict','Official2024 schedule: admission $22. Official2026 schedule, superseding2024: admission $37.','What is the admission price according to the2026 schedule?','$37'),
 ('missing','Cypress Observatory:12 Elm Road. Director: Jules. No telephone number listed.','What is the observatory telephone number?','INSUFFICIENT'),
 ('attribution','Ari wrote the script. Tessa illustrated the book. Jules designed the cover.','Who illustrated the book?','Tessa'),
]
cases=[c for c in cases if c['split']=='development']+[dict(id=f'holdout-v2-{i}',split='holdout',kind=k,evidence='SYNTHETIC TEST DOCUMENT\n'+e,question=q,expected=x) for i,(k,e,q,x) in enumerate(HOLDOUT)]
if (OUT/'fixed-cases.json').exists() and not (OUT/'fixed-cases-v1.json').exists():
    (OUT/'fixed-cases-v1.json').write_text((OUT/'fixed-cases.json').read_text())
(OUT/'fixed-cases.json').write_text(json.dumps(cases,indent=2))
class Capture:
 async def fit_context(self,m,s):return m,{}
 async def stream(self,model,m,s,tools=None):
  self.messages=m;self.tools=tools
  yield Event(terminal=True,finish_reason='stop')
async def main():
 p=argparse.ArgumentParser();p.add_argument('--url',default='http://127.0.0.1:8081');p.add_argument('--label',default='current');p.add_argument('--holdout',action='store_true');a=p.parse_args()
 db=sqlite3.connect('file:/Users/dashspencer/Library/Application Support/InnerMonologue/testing/im.sqlite3?mode=ro',uri=True)
 prompt=db.execute('select text from prompt_versions order by id desc limit1'.replace('limit1','limit 1')).fetchone()[0]
 model=LlamaCpp(a.url);settings=dict(model='echo',num_ctx=4096,max_tokens=128,temperature=0,seed=42)
 info=await model.inspect('echo');(OUT/f'{a.label}-native.json').write_text(json.dumps(info,indent=2))
 for c in cases:
  if (c['split']=='holdout') != a.holdout:continue
  capture=Capture()
  _=[e async for e in native_answer(capture,None,prompt,[],[],c['question'],settings,'auto',None,[])]
  payload=c['question']+'\nSupplied evidence:\n'+c['evidence']
  for condition in (['minimal','production'] if int(c['id'].split('-')[-1])%2==0 else ['production','minimal']):
   messages=[dict(x) for x in capture.messages]
   if condition=='minimal':messages[0]['content']='Answer only from supplied evidence. If the answer is missing or conflicting, say INSUFFICIENT. Give one short sentence. Do not invent facts.'
   messages[-1]['content']=payload
   options=dict(settings,_tools=capture.tools,_tool_choice='none')
   messages,budget=await model.fit_context(messages,options)
   tick=time.perf_counter();answer='';first=None;usage={}
   async for e in model.stream('echo',messages,options,tools=capture.tools):
    if e.content and first is None:first=time.perf_counter()-tick
    answer+=e.content
    if e.terminal:usage=e.usage
   row=dict(model=a.label,case=c,condition=condition,answer=answer,first_text=first,total=time.perf_counter()-tick,usage=usage,budget=budget,messages=messages)
   with (OUT/'diagnosis.jsonl').open('a') as f:f.write(json.dumps(row)+'\n')
   print(a.label,c['id'],condition,answer,flush=True)
asyncio.run(main())
