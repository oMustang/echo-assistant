"""Exact prose deduplication without destroying ordered table data."""
import re
import unicodedata


def clean_navigation(text):
    """Drop recognizable navigation lines, preserving facts and table structure."""
    noise = re.compile(r'(?i)^(?:share (?:on|this)\b.*|view (?:story )?comments|view source|more (?:to discover|in .{1,30})|like this story|sources page \d+(?: page \d+)*|this wasn[’\x27]t my experience|(?:home|menu|sign in|log in|subscribe|skip to content|all rights reserved|catalog))\s*[.!:]?$')
    return '\n'.join(line for line in text.splitlines() if not noise.fullmatch(line.strip()))


def deduplicate(text):
    seen = set()
    result = []
    for line in text.splitlines():
        # Repeated rows can belong to different tables/orderings. Their position
        # is evidence: deleting them globally silently changes the source.
        if line.lstrip().startswith('|'):
            result.append(line.strip())
            continue
        for block in re.split(r'(?<=[.!?])\s+', line):
            key = ' '.join(unicodedata.normalize('NFKC', block).casefold().split())
            if key and key not in seen:
                seen.add(key)
                result.append(block.strip())
    return '\n'.join(result)
