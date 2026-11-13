"""Measurement invariants; no local model required."""
import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location('benchmark', Path(__file__).parents[1]/'scripts/benchmark_latency.py')
bench = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bench)


def test_prefix_measures_serialized_characters_not_cache():
    assert bench.prefix('abcX', 'abcY') == 3
    assert bench.prefix('', 'abc') == 0
    assert bench.prefix('abc', 'abc') == 3


def test_summary_median_and_nearest_rank_p95():
    assert bench.percentile([1, 2, 3, 4], .5) == 2.5
    assert bench.percentile(list(range(1, 31)), .95) == 29
    assert bench.percentile([None], .95) is None


def test_distinct_evidence_has_known_gap():
    a, b = bench.Evidence(1), bench.Evidence(2)
    assert a.sources != b.sources
    assert '1001' in a.sources[0]['excerpt']
    assert 'No address or hours' in a.sources[0]['excerpt']


def test_native_memory_failure_is_not_zero(monkeypatch):
    def blocked(*args, **kwargs):
        raise PermissionError('blocked')
    monkeypatch.setattr(bench.subprocess, 'run', blocked)
    sample = bench.snapshot()
    assert sample['swap'] == {'error': 'blocked'}
    assert 'vm_pages' not in sample


def test_only_sequential_cases_retain_actual_packets_and_replies():
    pair = [dict(role='user', text='question', context_packet='exact evidence packet'),
            dict(role='assistant', text='actual generated answer')]
    class Stored:
        def messages(self, cid):
            assert cid == 'sequential'
            return pair
    for case in ('cache_control', 'unique', 'evidence', 'switch', 'personality_edit'):
        assert bench.retained_history(Stored(), 'sequential', case) == []
    for case in ('conversation', 'resume'):
        assert bench.retained_history(Stored(), 'sequential', case) == pair


async def test_native_benchmark_writes_answers_cache_tokens_and_summary(tmp_path, monkeypatch):
    import json
    import sys
    from im.db import DB
    from im.providers.base import Event
    from im import runtime
    production = tmp_path / 'production'
    db = DB(production)
    db.run('INSERT INTO prompt_versions(text,model) VALUES(?,?)', ('authoritative test personality', 'echo'))
    class NativeFixture:
        count = 0
        async def inspect(self, model):
            return {'template':'native', 'context':4096, 'template_sha256':'fixture'}
        async def fit_context(self, messages, settings):
            self.last_rendered = ('rendered', [1,2,3])
            return messages, {'rendered_input_tokens':3}
        async def stream(self, *args):
            self.count += 1
            yield Event(content='fixture answer')
            yield Event(terminal=True, finish_reason='stop',
                usage={'input_tokens':3, 'output_tokens':2, 'cached_tokens':0 if self.count==1 else 2,
                       'cache_status':'observed miss' if self.count==1 else 'observed reuse'},
                timings={'prefill_seconds':.01, 'decode_seconds':.01})
    monkeypatch.setattr(bench, 'provider', lambda settings: NativeFixture())
    monkeypatch.setattr(bench, 'snapshot', lambda: {'time':0})
    monkeypatch.setattr(runtime, 'load_manifest', lambda **kw: {'repository':runtime.REPOSITORY})
    monkeypatch.setenv('IM_DATA_DIR', str(production))
    monkeypatch.chdir(tmp_path)
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1]/'scripts'))
    monkeypatch.setattr(sys, 'argv', ['benchmark', '--runtime','llamacpp','--runs','1','--turns','2'])
    await bench.main()
    result = next((tmp_path/'benchmark-results').iterdir())
    rows = [json.loads(line) for line in (result/'runs.jsonl').read_text().splitlines()]
    assert len(rows)==8 and not any(row['error'] for row in rows)
    assert all(row['answer']=='fixture answer' for row in rows)
    assert rows[0]['telemetry']['prompt_eval_cached_count']==0
    assert rows[1]['telemetry']['usage']['cache_status']=='observed reuse'
    assert rows[1]['request']['actual_token_prefix']==3
    assert (result/'answers.md').is_file() and (result/'REPORT.md').is_file()
    assert not db.rows('SELECT * FROM messages')
