"""Cheap retrieval policy. No generation, full-history query, or tool execution."""
import re
from dataclasses import dataclass

@dataclass(frozen=True)
class Decision:
    web: bool
    query: str = ''
    reddit: bool = False
    reason: str = 'stable conversation'


def supported_entity(answer, sources):
    """Conservative exact phrase overlap, not named-entity inference."""
    normalized=' '.join(re.findall(r"[\w-]+", answer.casefold()))
    candidates=[]
    for source in sources:
        title=re.findall(r"[\w-]+",source.get('title',''))
        evidence=' '.join(re.findall(r"[\w-]+",source.get('excerpt','').casefold()))
        for size in range(min(5,len(title)),1,-1):
            for start in range(len(title)-size+1):
                phrase=' '.join(title[start:start+size]);lower=phrase.casefold()
                if lower in normalized and lower in evidence and any(w[:1].isupper() for w in title[start:start+size]):
                    candidates.append((size,phrase))
    return max(candidates,key=lambda item:item[0])[1] if candidates else None


def route(text, history, mode, hint='', research=None):
    if mode == 'off':
        return Decision(False, reason='disabled')
    # Discussion of retrieval is not an instruction to perform another lookup.
    if mode != 'always' and re.search(r"(?i)^(?:why|how|what happened|any ideas for a fix|can you explain)\b.*(?:search|snippet|retriev|code)|\b(?:word search|search (?:feature|function|button|engine)|only got snippets)\b", text):
        return Decision(False, reason='discussion of retrieval')
    retry = bool(re.fullmatch(r"(?i)\s*(?:check|check it|then run it|run it|try again|any rain|what about rain)[?!. ]*", text))
    if mode != 'always' and retry:
        for message in reversed(history[-16:]):
            if message['role'] != 'user': continue
            previous = message['text']
            if len(previous.split()) < 5: continue
            candidate = route(previous, [], 'auto')
            if candidate.web:
                query = candidate.query
                if re.search(r'(?i)rain|weather', text+' '+ ' '.join(m['text'] for m in history[-4:] if m['role']=='user')) and re.search(r'(?i)weather|rain', previous):
                    query += ' precipitation chance rain'
                return Decision(True, query, candidate.reddit, 'resolved retrieval follow-up')
            if candidate.reason != 'discussion of retrieval':
                break  # A substantive topic change ends this public lookup thread.
        return Decision(False, reason='missing retrieval referent')
    # Quoted instructions are data; negated search requests must stay direct.
    plain = re.sub(r'"[^"\n]*"|“[^”\n]*”', '', text)
    negated = bool(re.search(r"\b(?:don'?t|do not|without|no need to)\s+(?:\w+\s+){0,2}(?:search|browse|google|look up)\b", plain, re.I))
    explicit = bool(re.search(r"(?i)^(?:(?:echo[, ]+)?(?:can you|could you|please|would you|do a|do a quick|quick)\s+)*(?:search\b|google\b|look\s+up\b|browse\b)|\b(?:search (?:reddit|online|the web|for)|google search|check\b.{0,30}\b(?:reddit|weather|online)|see what\b.{0,20}\breddit)\b", plain))
    if re.search(r'(?i)^(?:explain|rewrite|translate|what does|define)\b', plain):
        explicit = False
    if re.search(r'(?i)^search (?:is|was|seems|does|did|works|worked|results|failed)\b', plain):
        explicit = False
    live = bool(re.search(r'\b(?:weather|rain|raining|rainfall|forecast|hours|their hours|open (?:today|now)|latest|brand new|in stock|stock price|current price|this Sunday|today|tonight|news)\b', plain, re.I))
    recommendation = bool(re.search(r'\b(?:recommend\w*|recs|good|best|find|where to|where can|where should)\b', plain, re.I))
    venue = bool(re.search(r'\b(?:brewery|breweries|store|shop|restaurant|course|dentist|cafe|bar|venue|play in)\b', plain, re.I))
    entity = bool(re.search(r'\b(?i:do you know|who is|who’s|who\'s)\s+[A-Z][\w-]+\s+[A-Z][\w-]+', plain))
    if mode != 'always' and not live and re.search(r'(?i)\b(?:what|which)\b.{0,45}\b(?:did you recommend|did you suggest|you recommended|you suggested)\b', plain):
        return Decision(False, reason='recall prior recommendation')
    specific = bool(re.search(r'(?i)\b(?:longest|shortest|yardage|scorecard|hole lengths|address|phone number)\b', plain) and re.search(r'(?i)\b(?:course|hole|store|shop|restaurant)\b', plain))
    wants = mode == 'always' or (not negated and (explicit or live or entity or specific or (recommendation and venue)))
    if not wants:
        return Decision(False)
    q = hint.strip() if mode == 'always' and hint.strip() else plain.strip()
    q = re.sub(r'(?i)\bsalvage(?=\s+denim)\b|\bselvegde\b', 'selvedge', q)
    q = re.sub(r'\bE\s+ninety\b', 'E90', q, flags=re.I)
    q = re.sub(r'(?i)\b(?:can you |could you |please |do a quick |google search|see what reddit (?:thinks|recommends)|search (?:online|the web))\b', ' ', q)
    # Only resolve explicit referential follow-ups, using one bounded USER turn.
    # Never leak saved cross-chat memory into a public search query.
    if re.search(r'\b(?:their|there|that place|it|those)\b', q, re.I) and len(q.split()) < 12 and not venue and not re.search(r'(?i)\b(?:rain|raining|weather|forecast)\b', q):
        # The newest substantive user request owns the topic, including a lookup
        # the previous router missed. Never skip it to find an older sourced entity.
        recent = [(i, m) for i, m in enumerate(history) if m['role']=='user']
        prior = ''
        for index, message in reversed(recent):
            candidate = message['text']
            prior = candidate
            # Only the answer paired with this latest request may resolve an entity.
            if index + 1 < len(history):
                reply = history[index + 1]
                if reply['role']=='assistant' and reply.get('status')=='complete':
                    prior = supported_entity(reply['text'], reply.get('sources', [])) or candidate
            if prior == candidate and len(candidate.split()) < 4:
                return Decision(False, reason='missing retrieval referent')
            break
        if not prior:
            return Decision(False, reason='missing retrieval referent')
        prior = re.sub(r'(?i)\bsalvage(?=\s+denim)\b|\bselvegde\b', 'selvedge', prior)
        q = prior[:140] + ' ' + q
    reddit = bool(re.search(r'\breddit\b', plain, re.I)) and not re.search(r'\b(?:not|except|excluding|avoid)\s+reddit\b', plain, re.I)
    q = ' '.join(q.split()).strip(' ,?.')[:220] or text[:220]
    if reddit:
        q = 'site:reddit.com ' + q
    return Decision(True, q, reddit, 'explicit' if explicit else 'current or specific information')
