"""Live, domain-varied evaluation of intent and spoken replies; no search requests or chat writes."""
import asyncio
import json
import re
import time
from datetime import datetime, timezone
from pathlib import Path

from im.config import data_dir
from im.context import build_context
from im.db import DB
from im.providers.intent import decide
from im.providers.llamacpp import LlamaCpp
from im.providers.search_policy import ANSWER_RULES

# These are behavioral probes, not examples in the model prompt.
CASES = [
    ('Define a search engine in plain English.', [], 'answer', []),
    ('Translate "search for nearby restaurants" into Spanish.', [], 'answer', []),
    ('Please don’t browse. Explain how tides work.', [], 'answer', []),
    ('Somewhere in Lisbon I could learn pottery on weekends?', [], 'search', ['Lisbon']),
    ('Is the aquarium in Monterey open tomorrow?', [], 'search', ['Monterey']),
    ('How much is a return train ticket from York to Leeds today?', [], 'search', ['York', 'Leeds']),
    ('Can you verify that?', ['What time does the Oslo library close today?', 'I don’t know.'], 'search', ['Oslo']),
    ('Look it up.', ['What’s the tallest tower in Toronto?', 'I’m not sure.',
                     'Actually, I need a bike repair shop in Portland.', 'I haven’t checked.'], 'search', ['Portland']),
    ('What about Sundays?', ['Find swimming pools in Bristol.', 'I haven’t checked yet.'], 'search', ['Bristol']),
    ('Why did your search fail?', ['Find a pottery class in Lisbon.', 'The lookup failed.'], 'answer', []),
    ('What time does it close?', [], 'clarify', []),
    ('Which one is cheaper?', ['I might buy a camera or a telescope.', 'Both could be fun.'], 'clarify', []),
    ('Give me a simple way to remember someone’s name.', [], 'answer', []),
    ('What kind of hands would you want on your robot body?', ['Tell me about Saturn.', 'It has rings.'], 'answer', []),
]
SPEECH_CASES = [
    'Hey Echo.',
    'Any advice for learning to draw?',
    'Give me three ideas for a rainy afternoon at home.',
    'I’m building you a robot body. What kind of hands would you like?',
    'Explain why leaves change color.',
]


def history(turns):
    return [dict(role='user' if i % 2 == 0 else 'assistant', text=t, status='complete')
            for i, t in enumerate(turns)]


async def main():
    model = LlamaCpp()
    info = await model.inspect('echo')
    db = DB(data_dir() / 'testing')
    prompt = db.prompt()['text']
    settings = dict(db.settings(), num_ctx=info['context'], temperature=0, seed=42)
    out = Path('benchmark-results') / datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S-semantic-evaluation')
    out.mkdir(parents=True)
    rows = []
    for text, prior, expected, terms in CASES:
        start = time.perf_counter()
        try:
            result = await decide(model, history(prior), text, settings, 'auto')
            action = result.reason.removeprefix('semantic ')
            passed = action == expected and all(t.casefold() in result.query.casefold() for t in terms)
            row = dict(kind='intent', request=text, history=prior, expected=expected,
                       actual=action, query=result.query, passed=passed)
        except Exception as e:
            row = dict(kind='intent', request=text, passed=False, error=str(e))
        row['seconds'] = time.perf_counter() - start
        rows.append(row)
        print(json.dumps(row), flush=True)
    for text in SPEECH_CASES:
        messages, _, _ = build_context(prompt, [], [], text, [], settings['num_ctx'],
            settings['max_tokens'], application_rules=ANSWER_RULES, compact=True,
            turn_context='Web retrieval status: not_requested.')
        messages, _ = await model.fit_context(messages, settings)
        start = time.perf_counter()
        answer, finish = '', None
        async for event in model.stream('echo', messages, settings):
            answer += event.content
            if event.terminal: finish = event.finish_reason
        row = dict(kind='speech', request=text, answer=answer, seconds=time.perf_counter()-start,
                   words=len(answer.split()), finish_reason=finish,
                   format_pass=bool(answer.strip()) and finish == 'stop' and not bool(
                       re.search(r'(?m)^\s*(?:[-*+]\s|\d+[.)]\s|#{1,6}\s)', answer)),
                   semantic_quality='human review required')
        rows.append(row)
        print(json.dumps(row), flush=True)
    (out/'results.json').write_text(json.dumps(rows, indent=2)+'\n')
    print('Review actual replies and query meaning:', out)

if __name__ == '__main__':
    asyncio.run(main())
