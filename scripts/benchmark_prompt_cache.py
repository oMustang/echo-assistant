"""Compare search prompt strategies against the pinned live runtime, without chat DB writes."""
import argparse
import asyncio
import json
import os
import statistics
import time
from datetime import datetime, timezone
from pathlib import Path

from im.providers.llamacpp import LlamaCpp
from im.providers.spoken_turn import native_answer
from im.runtime import ManagedRuntime


class Evidence:
    async def discover(self, query):
        return [dict(number=1, title='Synthetic museum fixture', url='https://example.com/museum',
                     excerpt='Synthetic museum fixture: admission costs 12 dollars for adults and 6 dollars for children.',
                     retrieved='fixture', snippet_only=False)]

    async def enrich(self, sources, query):
        return sources


class Measured(LlamaCpp):
    def __init__(self):
        super().__init__()
        self.previous = []
        self.requests = []

    async def stream(self, model, messages, settings, tools=None):
        _, tokens = await self.render_tokens(messages, tools)
        common = 0
        for a, b in zip(tokens, self.previous):
            if a != b:
                break
            common += 1
        self.previous = tokens
        row = dict(rendered_tokens=len(tokens), shared_prefix_tokens=common, tools_available=bool(tools))
        self.requests.append(row)
        async for event in super().stream(model, messages, settings, tools=tools):
            if event.terminal:
                row.update(usage=event.usage, timings=event.timings, finish_reason=event.finish_reason)
            yield event


async def run(args):
    model = Measured()
    info = await model.inspect('echo')
    settings = dict(model='echo', num_ctx=info['context'], max_tokens=128, temperature=0, seed=42)
    out = Path('benchmark-results') / datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S-prompt-cache')
    out.mkdir(parents=True, mode=0o700)
    rows = []
    previous_flag = os.environ.get('IM_STABLE_SEARCH_PROMPT')
    try:
        for candidate in (False, True):
            os.environ['IM_STABLE_SEARCH_PROMPT'] = '1' if candidate else '0'
            for repetition in range(args.runs + 1):
                history = []
                for question, mode in [
                    ('Hello, how are you?', 'auto'),
                    ('Describe a peaceful morning in three sentences.', 'off'),
                    ('Search for synthetic museum admission prices.', 'auto'),
                    ('Find the current admission price for the synthetic museum.', 'auto'),
                    ('Thanks. What were we discussing?', 'auto'),
                ]:
                    start = time.perf_counter()
                    model.requests = []
                    answer = ''
                    first_speech = None
                    try:
                        async for chunk in native_answer(model, Evidence(), 'Be natural and concise.', [], history,
                                                         question, settings, mode, None, []):
                            if chunk.get('_replace'):
                                answer = ''
                            if chunk.get('_speech_segment', {}).get('kind') == 'answer' and first_speech is None:
                                first_speech = time.perf_counter() - start
                            answer += chunk.get('message', {}).get('content', '')
                        row = dict(candidate=candidate, warmup=repetition == 0, question=question,
                                   seconds=time.perf_counter()-start, first_speech_seconds=first_speech,
                                   answer=answer, requests=model.requests)
                    except Exception as exc:
                        row = dict(candidate=candidate, warmup=repetition == 0, question=question,
                                   error=str(exc), requests=model.requests)
                    rows.append(row)
                    with (out/'runs.jsonl').open('a') as saved:
                        saved.write(json.dumps(row)+'\n')
                    print(json.dumps(row), flush=True)
                    if not row.get('error'):
                        history += [dict(role='user', text=question),
                                    dict(role='assistant', text=answer, status='complete')]
    finally:
        if previous_flag is None:
            os.environ.pop('IM_STABLE_SEARCH_PROMPT', None)
        else:
            os.environ['IM_STABLE_SEARCH_PROMPT'] = previous_flag
    summary = {}
    for candidate in (False, True):
        selected = [r for r in rows if r['candidate'] == candidate and not r['warmup']]
        times = [r['seconds'] for r in selected if 'seconds' in r]
        summary[str(candidate)] = dict(completed=len(times), errors=sum('error' in r for r in selected),
                                       median_seconds=statistics.median(times) if times else None)
    (out/'summary.json').write_text(json.dumps(summary, indent=2))
    print('Results:', out.resolve())
    print('Text/model timings only. Browser playback, TTS, live retrieval and full-context acceptance remain separate checks.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--runs', type=int, default=5, help='Measured repetitions per strategy, plus one warm-up')
    parser.add_argument('--start', action='store_true', help='Start/stop an owned pinned GPU server')
    args = parser.parse_args()
    if args.runs < 1:
        parser.error('--runs must be positive')
    runtime = ManagedRuntime() if args.start else None
    try:
        if runtime:
            runtime.start()
        asyncio.run(run(args))
    finally:
        if runtime:
            runtime.close()


if __name__ == '__main__':
    main()
