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
