import importlib.util
from pathlib import Path
import sys
from im.context import ContentFilter

sys.path.insert(0, str(Path(__file__).parents[1]/'scripts'))
spec = importlib.util.spec_from_file_location('quality_benchmark', Path(__file__).parents[1]/'scripts/benchmark_quality.py')
quality = importlib.util.module_from_spec(spec)
spec.loader.exec_module(quality)


def test_review_suite_has_forty_distinct_cases():
    assert len(quality.CASES) >= 40
    assert len({row[0] for row in quality.CASES}) == len(quality.CASES)


def test_invalid_citations_and_false_denial_fail_checks():
    result = quality.checks("i can't browse. [99]", [{'number':1}], True, True, ContentFilter())
    assert not result['valid_source_ids'] and not result['no_false_search_denial']
    assert quality.checks('amber [1]', [{'number':1}], True, True, ContentFilter())['valid_source_ids']


async def test_failed_and_empty_evidence_have_distinct_fixtures():
    import pytest
    assert await quality.FixtureSearch('weather_missing').discover('weather') == []
    with pytest.raises(OSError):
        await quality.FixtureSearch('failed_search').discover('hours')
