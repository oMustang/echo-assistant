"""Cheap retrieval policy. No generation, full-history query, or tool execution."""
import re
from dataclasses import dataclass

@dataclass(frozen=True)
class Decision:
    web: bool
    query: str = ''
    reddit: bool = False
    reason: str = 'stable conversation'


def route(text, history, mode, hint=''):
    if mode == 'off':
        return Decision(False, reason='disabled')
    # Quoted instructions are data; negated search requests must stay direct.
    plain = re.sub(r'"[^"\n]*"|“[^”\n]*”', '', text)
    negated = bool(re.search(r"\b(?:don'?t|do not|without|no need to)\s+(?:\w+\s+){0,2}(?:search|browse|google|look up)\b", plain, re.I))
    explicit = bool(re.search(r'\b(?:search|google|look\s+up|browse|check\b.{0,30}\b(?:reddit|weather|online)|see what\b.{0,20}\breddit)\b', plain, re.I))
    if re.search(r'(?i)^(?:explain|rewrite|translate|what does|define)\b', plain):
        explicit = False
    live = bool(re.search(r'\b(?:weather|hours|their hours|open (?:today|now)|latest|brand new|in stock|stock price|current price|this Sunday|today|tonight|news)\b', plain, re.I))
    recommendation = bool(re.search(r'\b(?:recommend\w*|recs|good|best|where to|where can|where should)\b', plain, re.I))
    venue = bool(re.search(r'\b(?:brewery|breweries|store|shop|restaurant|course|dentist|cafe|bar|venue|play in)\b', plain, re.I))
    entity = bool(re.search(r'\b(?i:do you know|who is|who’s|who\'s)\s+[A-Z][\w-]+\s+[A-Z][\w-]+', plain))
    wants = mode == 'always' or (not negated and (explicit or live or entity or (recommendation and venue)))
    if not wants:
        return Decision(False)
    q = hint.strip() if mode == 'always' and hint.strip() else plain.strip()
    q = re.sub(r'\bE\s+ninety\b', 'E90', q, flags=re.I)
    q = re.sub(r'(?i)\b(?:can you |could you |please |do a quick |google search|see what reddit (?:thinks|recommends)|search (?:online|the web))\b', ' ', q)
    # Only resolve explicit referential follow-ups, using one bounded USER turn.
    # Never leak saved cross-chat memory into a public search query.
    if re.search(r'\b(?:their|there|that place|it|those)\b', q, re.I) and len(q.split()) < 12:
        prior = next((m['text'] for m in reversed(history) if m['role']=='user'), '')
        q = prior[:140] + ' ' + q
    reddit = bool(re.search(r'\breddit\b', plain, re.I)) and not re.search(r'\b(?:not|except|excluding|avoid)\s+reddit\b', plain, re.I)
    q = ' '.join(q.split()).strip(' ,?.')[:220] or text[:220]
    if reddit:
        q = 'site:reddit.com ' + q
    return Decision(True, q, reddit, 'explicit' if explicit else 'current or specific information')
