"""Independent entity-to-official-source discovery through public Wikimedia APIs.
No API account, guessed hostname or catalog of known entities is used.
"""
import asyncio,time
from urllib.parse import quote
import httpx
from .search import public_target,terms

NEXT_REQUEST = 0.0
COOLDOWNS = {}

async def api(client,url,**kwargs):
    global NEXT_REQUEST
    host=url.split('/')[2]
    if COOLDOWNS.get(host,0)>time.monotonic():
        raise ValueError('Source index is in cooldown after rate limiting.')
    now=time.monotonic();delay=max(0,NEXT_REQUEST-now);NEXT_REQUEST=max(now,NEXT_REQUEST)+1.05
    if delay:await asyncio.sleep(delay)
    response=await client.get(url,**kwargs)
    if response.status_code==429:
        try:seconds=max(180,int(response.headers.get('retry-after','180')))
        except ValueError:seconds=180
        COOLDOWNS[host]=time.monotonic()+seconds
    response.raise_for_status()
    return response

async def discover(query,trace):
    async with httpx.AsyncClient(timeout=2,trust_env=False,headers={'User-Agent':'InnerMonologue/0.1 (local source discovery)'}) as c:
        words=query.strip(' .?"').split()
        results=[]
        # Bounded prefix relaxation resolves entity-first requests without an
        # extra inference call. Category/location questions may remain unresolved.
        variants=list(dict.fromkeys([query,' '.join(words[:max(2,len(words)//2)]),' '.join(words[:2])]))
        for text in variants:
            r=await api(c,'https://en.wikipedia.org/w/api.php',params=dict(action='query',list='search',srsearch=text,srlimit=3,format='json'))
            r.raise_for_status();results=r.json().get('query',{}).get('search',[])
            trace['requests'].append(dict(provider='wikimedia',query=text,count=len(results)))
            eligible=[item for item in results if len(terms(item['title'])&terms(query))>=2]
            if eligible:break
        if not eligible:return []
        wanted=terms(query)
        best=max(eligible,key=lambda r:len(terms(r['title'])&wanted)-.3*len(terms(r['title'])-wanted))
        title=best['title']
        r=await api(c,'https://en.wikipedia.org/w/api.php',params=dict(action='query',prop='pageprops|extracts',explaintext=1,exintro=1,titles=title,format='json'))
        r.raise_for_status();page=next(iter(r.json().get('query',{}).get('pages',{}).values()),{})
        result=[dict(number=1,url='https://en.wikipedia.org/wiki/'+quote(title.replace(' ','_')),title=title,excerpt=page.get('extract',''),snippet_only=False,evidence_kind='encyclopedia_intro',retrieved='live Wikimedia API')]
        entity=page.get('pageprops',{}).get('wikibase_item')
        if entity:
            try:
                r=await api(c,'https://www.wikidata.org/w/api.php',params=dict(action='wbgetclaims',entity=entity,property='P856',format='json'))
                claims=r.json().get('claims',{}).get('P856',[])
            except (httpx.HTTPError,ValueError):
                trace['partial_reason']='Official-domain metadata unavailable; encyclopedia extraction retained.'
                claims=[]
            for claim in claims[:2]:
                url=claim.get('mainsnak',{}).get('datavalue',{}).get('value')
                if isinstance(url,str):
                    try:await public_target(url)
                    except (OSError,ValueError):continue
                    result.insert(0,dict(number=0,url=url,title=title+' official website (Wikidata)',excerpt='',snippet_only=True,official_domain_provenance='Wikidata P856',retrieved='live Wikidata API'))
        return [s|dict(number=i+1) for i,s in enumerate(result)]
