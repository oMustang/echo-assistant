"""Private isolated Echo diagnostic: synthetic conversations and local rendered prompts."""
import argparse, asyncio, hashlib, json, sqlite3, time, platform, subprocess, re, math
from statistics import median
from pathlib import Path
from datetime import datetime, timezone
import httpx
from im.config import data_dir, DEFAULTS, OLLAMA
from im.context import estimate, ContentFilter
from im.db import DB
from im.memory import Memory
from im.providers.factory import provider
from im.providers.base import Event
from im.providers.search_policy import answer_turn


def fingerprint(value):
    return hashlib.sha256(value.encode()).hexdigest()


def prefix(a, b):
    for i, (x, y) in enumerate(zip(a, b)):
        if x != y:
            return i
    return min(len(a), len(b))


def percentile(values, p):
    values = sorted(v for v in values if v is not None)
    if not values:
        return None
    return median(values) if p == .5 else values[max(0, min(len(values)-1, math.ceil(len(values)*p)-1))]


def retained_history(db, cid, case):
    return db.messages(cid) if case in ('conversation', 'resume') else []


class Evidence:
    def __init__(self, i):
        self.sources = [dict(number=1, title=f'Synthetic fixture {i}',
            url=f'https://example.com/fixture/{i}',
            excerpt=f'The synthetic store is Cedar-{i:03d}. Its stock code is {1000+i}. No address or hours are supplied.',
            retrieved='fixture', snippet_only=False)]
    async def discover(self, q): return self.sources
    async def enrich(self, sources, q): return sources


class Recorder:
    def __init__(self, runtime='ollama'):
        self.provider = provider({'runtime': runtime})
        self.previous = ''
        self.previous_tokens = []
        self.request = {}

    @property
    def capabilities(self):
        return getattr(self.provider, 'capabilities', frozenset())

    async def inspect(self, model):
        return await self.provider.inspect(model)

    async def fit_context(self, messages, settings):
        if hasattr(self.provider, 'fit_context'):
            return await self.provider.fit_context(messages, settings)
        return messages, {}

    async def stream(self, model, messages, settings, tools=None):
        serialized = json.dumps(messages, ensure_ascii=False, separators=(',', ':'))
        self.request = dict(prompt_sha256=fingerprint(serialized),
            serialized_prefix_characters=prefix(self.previous, serialized),
            serialized_characters=len(serialized), actual_token_prefix=None,
            tokenizer_limitation='No native rendered template/tokenizer exposed by this provider.',
            message_hashes=[fingerprint(m.get('content') or json.dumps(m.get('tool_calls',[]))) for m in messages],
            estimated_history_tokens=sum(estimate(m.get('content') or '') for m in messages[1:-1]))
        if hasattr(self.provider, 'last_rendered'):
            rendered, tokens = self.provider.last_rendered
            self.request.update(rendered_prompt=rendered, rendered_sha256=fingerprint(rendered),
                rendered_tokens=tokens, rendered_input_tokens=len(tokens),
                actual_token_prefix=prefix(self.previous_tokens, tokens),
                prefix_semantics='Input-to-input common rendered tokens; actual reuse is provider usage.cached_tokens.',
                tokenizer_limitation=None)
            self.previous_tokens = tokens
        self.previous = serialized
        tick = time.perf_counter()
        async for item in self.provider.stream(model, messages, settings, tools):
            if '_response_format' in settings or 'native_tools' in self.capabilities:
                yield item
                continue
            if isinstance(item, Event):
                item = item.application_chunk()
            if item.get('done'):
                item['provider_wall_seconds'] = time.perf_counter() - tick
            yield item


def snapshot():
    row = {'time': time.time(), 'rss_units': 'KiB; ps RSS, not Metal allocation or physical footprint'}
    for name, command in [('vm_stat', ['/usr/bin/vm_stat']),
            ('swap', ['/usr/sbin/sysctl', 'vm.swapusage']),
            ('pressure', ['/usr/bin/memory_pressure', '-Q']),
            ('processes', ['/bin/ps', '-axo', 'pid=,rss=,comm='])]:
        try:
            r = subprocess.run(command, capture_output=True, text=True, timeout=4)
            value = r.stdout.strip()
            row[name] = value if r.returncode == 0 else {'error': r.stderr.strip()}
            if name == 'processes':
                row[name] = '\n'.join(s for s in value.splitlines() if any(k in s.lower() for k in ('ollama', 'llama', 'mlx', 'python', 'docker')))
            if name == 'vm_stat' and r.returncode == 0:
                page = re.search(r'page size of (\d+)', value)
                row['page_bytes'] = int(page[1]) if page else None
                row['vm_pages'] = {k.strip(): int(v) for k,v in re.findall(r'^([^:\n]+):\s+(\d+)\.', value, re.M)}
        except Exception as e:
            row[name] = {'error': str(e)}
    return row


async def sample_memory(out, stop):
    previous = None
    with (out/'memory.jsonl').open('w') as log:
        while True:
            row = await asyncio.to_thread(snapshot)
            pages = row.get('vm_pages', {})
            row['counter_delta_pages'] = {k: pages[k]-previous[k] for k in ('Swapins', 'Swapouts', 'Pageins', 'Pageouts') if previous and k in pages and k in previous}
            previous = pages
            log.write(json.dumps(row)+'\n'); log.flush()
            if stop.is_set(): break
            try: await asyncio.wait_for(stop.wait(), timeout=1)
            except asyncio.TimeoutError: pass


async def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--runtime', choices=['ollama', 'llamacpp'], help='Explicit diagnostic runtime; never changes production settings')
    parser.add_argument('--runs', type=int, default=30)
    parser.add_argument('--turns', type=int, default=100)
    parser.add_argument('--normal-sampling', action='store_true')
    parser.add_argument('--seed', type=int, default=42)
    parser.add_argument('--lifecycle', action='store_true', help='Measure idle/unload/reload after the conversation suite')
    args = parser.parse_args()
    if min(args.runs, args.turns) < 1: parser.error('counts must be positive')
    settings = DEFAULTS.copy(); prompt = 'You are Echo. Answer briefly.'; prefs = []
    path = data_dir()/'im.sqlite3'
    if path.exists():
        with sqlite3.connect(path.as_uri()+'?mode=ro', uri=True) as db:
            settings.update({k:json.loads(v) for k,v in db.execute('SELECT key,value FROM settings')})
            saved = db.execute('SELECT text FROM prompt_versions ORDER BY id DESC LIMIT 1').fetchone()
            if saved: prompt = saved[0]
            prefs = [dict(text=t, enabled=bool(e)) for t,e in db.execute('SELECT text,enabled FROM preferences')]
    settings['num_ctx'] = 4096  # Legacy controlled baseline; native capacity is read below
    if not args.normal_sampling: settings.update(seed=args.seed, temperature=0)
    if args.runtime: settings['runtime'] = args.runtime
    if args.lifecycle and settings['runtime'] != 'ollama':
        parser.error('--lifecycle is a legacy Ollama baseline diagnostic only')
    model = Recorder(settings['runtime'])
    model.request = {}
    runtime_log = (Path.home()/'.ollama/logs/server.log' if settings['runtime']=='ollama' else data_dir()/'llamacpp.log')
    log_offset = runtime_log.stat().st_size if runtime_log.exists() else 0
    info = await model.inspect(settings['model'])
    if settings['runtime'] == 'llamacpp':
        settings['num_ctx'] = info['context']
    out = Path('benchmark-results')/datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S-%f-v3')
    out.mkdir(parents=True, mode=0o700)
    db = DB(out/'isolated-profile'); recall = Memory(db)
    # Production personality is used in RAM only; synthetic database contains no copied private history.
    meta = dict(version=3, runtime=settings['runtime'], platform=platform.platform(), context=settings['num_ctx'], model=settings['model'],
        details=info.get('details'), model_info=info.get('model_info'),
        template_sha256=fingerprint(info.get('template', '')), parameters=info.get('parameters'),
        prompt_sha256=fingerprint(prompt), preference_hash=fingerprint(json.dumps(prefs)),
        max_tokens=settings['max_tokens'], thinking=False, sampling='normal' if args.normal_sampling else {'seed':args.seed,'temperature':0},
        exact_token_counts='Rendered tokens and native timings when exposed; estimates labeled separately.',
        exclusions=['live web', 'speech generation', 'normal stack controlled comparison', 'physical footprint (RSS only)'])
    if settings['runtime'] == 'ollama':
        async with httpx.AsyncClient(base_url=OLLAMA, trust_env=False) as client:
            for key, endpoint in [('provider_version','/api/version'), ('loaded_before','/api/ps'), ('model_tags','/api/tags')]:
                response = await client.get(endpoint); response.raise_for_status(); meta[key] = response.json()
    else:
        from im.runtime import load_manifest
        meta['artifact_manifest'] = load_manifest(verify=False)
        meta['template_sha256'] = info['template_sha256']
        if info.get('context') != settings['num_ctx']:
            raise RuntimeError('Runtime did not confirm the pinned 4096 context')
    (out/'metadata.json').write_text(json.dumps(meta, indent=2))
    stop = asyncio.Event(); sampler = asyncio.create_task(sample_memory(out, stop)); rows = []
    print('Results:', out.resolve(), flush=True)
    try:
        with (out/'runs.jsonl').open('w') as log:
            groups = [('cache_control',args.runs), ('unique',args.runs), ('evidence',args.runs), ('conversation',args.turns), ('switch',1), ('personality_edit',1), ('resume',1)]
            for case, count in groups:
                cid = 'sequential' if case in ('conversation','resume') else case
                db.run('INSERT OR IGNORE INTO conversations(id,title) VALUES(?,?)',(cid,cid))
                previous_omitted = 0
                for i in range(count):
                    q = 'Say hello briefly.'
                    mode = 'off'
                    if case == 'unique': q = f'What is {17+i} plus {31+i}? Give the result briefly.'
                    if case == 'evidence': q = f'Search for synthetic store Cedar-{i:03d}: give its stock code and address, if verified.'; mode = 'on'
                    if case == 'conversation':
                        q = f'Log entry {i}: my synthetic project item-{i:03d} has code {7000+i}. Acknowledge briefly.'
                        if i == 0: q = 'Remember that my synthetic project lighthouse code is amber-741. Acknowledge briefly.'
                        elif i % 10 == 9: q = 'What is my lighthouse code?'
                    if case == 'resume': q = 'What is my lighthouse code?'
                    turn_started = time.perf_counter()
                    h = retained_history(db, cid, case)
                    memory_tick = time.perf_counter()
                    memories = recall.retrieve(q,cid) if case in ('conversation','resume') else []
                    turn = f'{case}-{i:03d}'; uid = turn+'-u'
                    db.run('INSERT INTO messages(id,conversation_id,role,text,status,turn_id) VALUES(?,?,?,?,?,?)',(uid,cid,'user',q,'complete',turn))
                    recall.save_explicit(q,uid)
                    memory_seconds = time.perf_counter() - memory_tick
                    evidence = Evidence(i); f = ContentFilter(); done = {}; budget = {}; packet = ''; status = {}; sources = []
                    thinking_chars = 0; thinking_chunks = 0; first = None; tick = turn_started; error = None
                    model.request = {}
                    try:
                        async for chunk in answer_turn(model,evidence,prompt+ ('\nFor this isolated test, use one sentence.' if case=='personality_edit' else ''),prefs,h,q,settings,mode,memories=memories):
                            if '_packet' in chunk: packet = chunk['_packet']
                            if '_sources' in chunk: sources = chunk['_sources']
                            status.update(chunk.get('_status',{})); budget = status.get('context',{})
                            msg = chunk.get('message',{}); thinking = msg.get('thinking','')
                            thinking_chars += len(thinking); thinking_chunks += bool(thinking)
                            old = f.reset_count; visible = f.feed(msg.get('content',''))
                            if f.reset_count != old: first = None
                            if visible.strip() and first is None: first = time.perf_counter()-tick
                            if chunk.get('done'): done = {k:v for k,v in chunk.items() if k != 'message'}
                        old = f.reset_count
                        tail = f.feed('',final=True)
                        if f.reset_count != old: first = None
                        if tail.strip() and first is None: first = time.perf_counter()-tick
                    except Exception as e: error = str(e)
                    answer = f.visible.strip()
                    if not error and (not done or not answer):
                        error = 'Missing completion record' if not done else 'Blank answer'
                    db.run('INSERT INTO message_context VALUES(?,?)',(uid,packet))
                    db.run('INSERT INTO messages(id,conversation_id,role,text,status,turn_id) VALUES(?,?,?,?,?,?)',(turn+'-a',cid,'assistant',answer,'complete' if done and not error and done.get('done_reason') != 'length' and answer else 'interrupted',turn))
                    omitted = budget.get('omitted_turns',0)
                    row = dict(start_unix=time.time()-(time.perf_counter()-tick), end_unix=time.time(), case=case, case_id=turn, conversation_id=cid, question=q, sources=sources,
                        answer=answer, empty=not answer, truncated=done.get('done_reason')=='length',
                        first_text_seconds=first,total_seconds=time.perf_counter()-tick,
                        thinking_characters=thinking_chars,thinking_chunks=thinking_chunks, inline_thinking_detected=f.detected,filter_resets=f.reset_count,
                        telemetry=done,local_memory_seconds=memory_seconds,context=budget,status=status,request=model.request,
                        retirement=omitted>previous_omitted, recalled_memory_ids=[m['id'] for m in memories],
                        recall_correct=('amber-741' in answer.lower()) if 'What is my lighthouse' in q else None,
                        transition=i==0, error=error)
                    previous_omitted=omitted
                    for k in ('load','prompt_eval','eval'):
                        row[k+'_seconds']=done.get(k+'_duration',0)/1e9 if k+'_duration' in done else None
                    log.write(json.dumps(row)+'\n');log.flush();rows.append(row)
                    print(turn, 'first',round(first,3) if first else None,'total',round(row['total_seconds'],3),'omitted',omitted,'answer',answer[:160],flush=True)
    finally:
        stop.set(); await sampler
        summary = {}
        for case in dict.fromkeys(r['case'] for r in rows):
            subset = [r for r in rows if r['case']==case]
            summary[case] = {'count':len(subset),'errors':sum(bool(r['error']) for r in subset),'empty':sum(r['empty'] for r in subset),'truncated':sum(r['truncated'] for r in subset),'retirements':sum(r['retirement'] for r in subset)}
            for label, group in [('all',subset),('first',subset[:1]),('later',subset[1:])]:
                summary[case][label] = {k:{'median':percentile([r[k] for r in group],.5),'p95':percentile([r[k] for r in group],.95)} for k in ('first_text_seconds','total_seconds','prompt_eval_seconds')}
        (out/'summary.json').write_text(json.dumps(summary,indent=2))
        # Export only cache/memory counters produced during this run, never log prompts.
        if runtime_log.exists():
            with runtime_log.open() as stream:
                stream.seek(log_offset)
                safe = [line.strip() for line in stream if re.search(r'source=(?:prefix_cache|pipeline)\.go:.*msg=(?:"cache (?:hit|miss)"|memory)', line) or (settings['runtime']=='llamacpp' and re.search(r'cache_n|prompt eval time|eval time|n_past|n_prompt_tokens|n_tokens|Metal.*buffer size', line))]
            (out/'runtime-counters.log').write_text('\n'.join(safe)+'\n')
        (out/'answers.md').write_text('\n\n'.join(f"## {r['case_id']}\n{r['question']}\n\n{r['answer'] or '[EMPTY]'}\n\nError: {r['error'] or 'none'}" for r in rows)+'\n')
        from benchmark_report import report
        report(out)
    if args.lifecycle:
        from benchmark_lifecycle import run
        await run(out)

if __name__ == '__main__': asyncio.run(main())
