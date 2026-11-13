"""Coherent evidence units ranked across documents; no generated summaries."""
import math,re,html
from collections import Counter
from .context import estimate,table_window
from .providers.search import terms


def clean_markdown(text):
    """Rank visible text, not image filenames, link targets or HTML tags."""
    text=re.sub(r'!\[[^\]]*\]\((?:[^()]|\([^()]*\))*\)','',text)
    text=re.sub(r'\[([^\]]+)\]\((?:[^()]|\([^()]*\))*\)',r'\1',text)
    text=re.sub(r'<[^>]+>','',text)
    return html.unescape(text)


def units(text):
    """Keep table labels/rows and prose paragraphs intact."""
    output=[];pending=[];table=[];heading=''
    def flush():
        if pending:
            output.append('\n'.join(pending));pending.clear()
    for line in text.splitlines():
        line=line.strip()
        if line.startswith('|'):
            if not table:
                flush()
            table.append(line);continue
        if table:
            output.append(heading+'\n'+'\n'.join(table));table=[];heading=''
        if not line:flush();continue
        if len(line)<100 and not re.search(r'[.!?]$',line):
            flush()
            if line.startswith('#') and heading:
                output.append(heading);heading=''
            heading=(heading+'\n'+line).strip()
            if len(heading)>450:output.append(heading);heading=''
        else:
            if heading:pending.append(heading);heading=''
            pending.append(line)
            if sum(map(len,pending))>900:flush()
    if table:output.append(heading+'\n'+'\n'.join(table))
    flush()
    if heading:output.append(heading)
    return [x for x in output if len(x)>20]


def select(sources,query,budget=680):
    """BM25 prioritizes distinctive terms; lexical score does not prove support."""
    rows=[]
    for index,source in enumerate(sources):
        if source.get('snippet_only',True):continue
        for unit in units(source.get('selection_text',source['excerpt'])):
            if estimate(unit)>240:
                if any(l.startswith('|') for l in unit.splitlines()):
                    unit=table_window(unit,query,240)
                # Long coherent prose remains in archive; avoid arbitrary clipping.
                else:continue
            if unit:rows.append((index,unit,Counter(re.findall(r'[a-z0-9]{2,}',unit.lower()))))
    if not rows:return sources
    wanted=terms(query);df=Counter(t for _,_,c in rows for t in c);avg=sum(sum(c.values()) for _,_,c in rows)/len(rows)
    recommendation = bool(re.search(r'\b(?:best|recommend\w*|top|suggest\w*)\b',query,re.I))
    ranked=[]
    for i,text,c in rows:
        length=sum(c.values());score=0
        for token in wanted:
            f=c[token]
            if f:score+=math.log(1+(len(rows)-df[token]+.5)/(df[token]+.5))*f*2.2/(f+1.2*(.25+.75*length/avg))
        # Lists must retain actual option labels, rather than only an SEO introduction.
        # This is a structural entry-heading signal, not a preferred business/site list.
        heading=text.split('\n',1)[0].strip('# ')
        if recommendation and score>0 and '\n' in text and 1<=len(heading.split())<=6 and heading[:1].isupper() and not (terms(heading)&wanted):
            score+=2.5
        if score>0:ranked.append((score,i,text))
    chosen={};seen=set();used=0
    for score,i,text in sorted(ranked,reverse=True):
        if len(chosen)>=3 and i not in chosen:continue
        if len(chosen.get(i,[]))>=2 or text.casefold() in seen:continue
        cost=estimate(text)+12
        if used+cost>budget:continue
        chosen.setdefault(i,[]).append(text);used+=cost;seen.add(text.casefold())
    # Actual selected spans travel with raw documents. Downstream budgets once,
    # without re-ranking sentences or filling spare space with irrelevant prose.
    return [s|dict(evidence_selected=True,input_excerpt='\n\n'.join(chosen.get(i,[]))) for i,s in enumerate(sources)]
