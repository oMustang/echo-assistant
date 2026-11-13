"""Render saved Echo measurements without contacting a model."""
import json, sys, math
from pathlib import Path
from statistics import median


def report(path):
    path = Path(path)
    rows = [json.loads(x) for x in (path/'runs.jsonl').read_text().splitlines()]
    samples = [json.loads(x) for x in (path/'memory.jsonl').read_text().splitlines()]
    context = json.loads((path/'metadata.json').read_text()).get('context', 'unrecorded')
    lines = ['# Echo runtime diagnostic', '', f'Context: {context}. Saved personality used unchanged except the isolated edit case. Synthetic chats only.', '',
        '| Group | Count | Median first text (s) | p95 first text (s) | Median completion (s) | Empty / truncated |',
        '|---|---:|---:|---:|---:|---:|']
    for case in dict.fromkeys(r['case'] for r in rows):
        group = [r for r in rows if r['case']==case]
        first = sorted(r['first_text_seconds'] for r in group if r['first_text_seconds'] is not None)
        if first:
            lines.append(f"| {case} | {len(group)} | {median(first):.3f} | {first[max(0, math.ceil(len(first)*.95)-1)]:.3f} | {median(r['total_seconds'] for r in group):.3f} | {sum(r['empty'] for r in group)} / {sum(r['truncated'] for r in group)} |")
    recalls = [r for r in rows if r['recall_correct'] is not None]
    lines += ['',f"History retirement events: {sum(r['retirement'] for r in rows)}. Recall checks: {sum(r['recall_correct'] for r in recalls)}/{len(recalls)} contain the expected synthetic code.",
        f"Cached-token telemetry supplied on {sum('prompt_eval_cached_count' in r['telemetry'] for r in rows)}/{len(rows)} responses. Missing fields are not zero cache hits.",
        f"Filter resets: {sum(r['filter_resets'] for r in rows)}. Inline thinking detected: {sum(r['inline_thinking_detected'] for r in rows)}. Dedicated thinking characters: {sum(r['thinking_characters'] for r in rows)}.", '']
    for counter in ('Swapins','Swapouts'):
        available = [s for s in samples if counter in s.get('vm_pages',{})]
        if available:
            first,last = available[0],available[-1]
            delta = last['vm_pages'][counter]-first['vm_pages'][counter]
            lines.append(f"System {counter}: {delta} pages ({delta*last['page_bytes']/2**30:.3f} GiB) during sampling; not attributable exclusively to Echo.")
    compressed = [s['vm_pages']['Pages occupied by compressor']*s['page_bytes']/2**30 for s in samples if 'Pages occupied by compressor' in s.get('vm_pages',{})]
    if compressed: lines.append(f'Compressor physical storage: {min(compressed):.2f}–{max(compressed):.2f} GiB.')
    lines += ['', '## Answer review', '']
    for r in rows:
        if r['case'] in ('evidence','personality_edit','resume') or r['recall_correct'] is not None:
            lines += [f"### {r['case_id']}", r['question'], '', r['answer'], '']
    lines += ['## Limits', '', 'Arithmetic is a narrow speed control, not a general reasoning test. Fixed synthetic evidence is not live search latency. Recall checks are literal-code checks, not a full memory quality grade. RSS omits Metal allocations; inspect native allocation logs separately. System free percentage is not the Activity Monitor pressure color. Rendered token IDs are native when exposed; serialized character prefixes and component estimates do not establish cache reuse. Native cache counters are reported separately. No replacement model has passed a held-out personality/grounding suite. Sampling adds measurement overhead. Initial and prompt-change requests remain in summaries.']
    (path/'REPORT.md').write_text('\n'.join(lines)+'\n')
    print(path/'REPORT.md')

if __name__=='__main__': report(sys.argv[1])
