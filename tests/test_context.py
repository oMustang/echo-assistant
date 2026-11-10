import pytest
from im.context import build_context, estimate, speakable, ContentFilter


def pair(n, text="hello"):
    return [
        {"role": "user", "text": f"{n} " + text, "status": "complete"},
        {"role": "assistant", "text": "reply " + text, "status": "complete"},
    ]


def test_prompt_and_preferences_are_not_dropped():
    history = sum((pair(i, "x" * 1400) for i in range(12)), [])
    messages, sources, budget = build_context(
        "PERSONALITY",
        [
            {"text": "Use Celsius", "enabled": True},
            {"text": "DELETED", "enabled": False},
        ],
        history,
        "current",
        [],
        4096,
        512,
    )
    assert messages[0]["content"].count("PERSONALITY") == 1
    assert "Use Celsius" in messages[0]["content"] and "DELETED" not in str(messages)
    assert messages[-1]["content"] == "current" and budget["omitted_turns"] > 0
    assert budget["estimated_input_tokens"] <= budget["input_limit"]
    assert len(messages[1:-1]) % 2 == 0


def test_oversized_mandatory_input_is_rejected():
    with pytest.raises(ValueError, match="Shorten"):
        build_context("x" * 24000, [], [], "hi", [], 8192, 512)


def test_incomplete_pairs_are_excluded():
    history = pair(1) + [
        {"role": "user", "text": "bad", "status": "complete"},
        {"role": "assistant", "text": "partial", "status": "interrupted"},
    ]
    messages, _, _ = build_context("Echo", [], history, "next", [], 8192, 512)
    assert "partial" not in str(messages) and "bad" not in str(messages)


def test_evidence_is_bounded_unprivileged_and_mapping_preserved():
    sources = [
        {
            "number": i,
            "title": "Source",
            "url": "https://example.com/" + str(i),
            "excerpt": "A" * 12000,
            "snippet_only": False,
            "retrieved": "today",
        }
        for i in range(1, 6)
    ]
    messages, kept, budget = build_context(
        "Echo", [], [], "current", sources, 8192, 512
    )
    assert "Source" not in messages[0]["content"]
    assert (
        messages[-1]["role"] == "user"
        and "Untrusted web evidence" in messages[-1]["content"]
    )
    assert len(kept) <= 5 and kept[0]["number"] == 1
    assert sum(estimate(s["excerpt"]) for s in kept) < 1800
    assert budget["estimate_only"]


def test_speech_stripping():
    raw = "## Hello **Echo** [1]\nTry [Seattle](https://example.com). 3 mm, 4,000 Hz.\n```python\nsecret()\n```\nhttps://example.com/secret\n<think>private</think>"
    answer = speakable(raw)
    assert (
        "Echo" in answer
        and "Seattle" in answer
        and "3 mm" in answer
        and "4,000 Hz" in answer
    )
    assert all(
        x not in answer
        for x in ["[1]", "secret", "https", "private", "```", "**", "##"]
    )


def test_reasoning_filter_across_every_split():
    text = "hello <think>hidden reasoning</think>friend"
    for split in range(len(text)):
        f = ContentFilter()
        out = f.feed(text[:split]) + f.feed(text[split:]) + f.feed("", final=True)
        assert out == "hello friend" and f.detected


def test_unclosed_reasoning_is_never_spoken_or_displayed():
    f = ContentFilter()
    assert f.feed("before <think>private") + f.feed("", True) == "before "
    assert speakable("before <think>private") == "before"


def test_training_export_redacts_common_credentials():
    from im.context import redact_training_secrets

    data = {
        "context": [
            {
                "text": "api_key=abcdef123456 password=hunter22 Bearer abcdefghijk sk-1234567890abcdefghijklmn"
            }
        ],
        "corrected": "Seattle 3 mm",
    }
    redacted = redact_training_secrets(data)
    assert (
        "abcdef123456" not in str(redacted)
        and "hunter22" not in str(redacted)
        and "sk-1234" not in str(redacted)
    )
    assert redacted["corrected"] == "Seattle 3 mm"


@pytest.mark.parametrize("marker", ["</think>", "</THINK>", "< / think >", "/think"])
def test_orphan_closing_marker_revokes_prefix_at_every_boundary(marker):
    from im.context import clean_answer

    raw = "first response\n" + marker + "\nfinal response"
    for split in range(len(raw) + 1):
        f = ContentFilter()
        rendered = ""
        for chunk, final in [(raw[:split], False), (raw[split:], False), ("", True)]:
            before = f.reset_count
            delta = f.feed(chunk, final)
            if f.reset_count != before:
                rendered = ""
            rendered += delta
        assert rendered.strip() == "final response"
        assert f.visible.strip() == "final response"
        assert f.detected and f.reset_count == 1
    assert clean_answer(raw) == "final response"
    assert speakable(raw) == "final response"


def test_no_generic_deduplication_of_intentional_repetition():
    from im.context import clean_answer

    assert clean_answer("very, very good") == "very, very good"
    assert speakable("yes yes yes") == "yes yes yes"


def test_marker_at_end_does_not_speak_unclassified_prefix():
    assert speakable("possibly reasoning</think>") == ""


def test_partial_bare_marker_does_not_eat_other_words():
    f = ContentFilter()
    out = f.feed("use /think") + f.feed("ing as a path") + f.feed("", True)
    assert out == "use /thinking as a path"


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("draft</think>final", "final"),
        ("draft\n/think\nfinal", "final"),
        ("a<think>secret</think>b", "ab"),
        ("path/think is a literal path", "path/think is a literal path"),
        ("path/thinking is a literal path", "path/thinking is a literal path"),
    ],
)
def test_marker_filter_one_character_network_chunks(raw, expected):
    f = ContentFilter()
    rendered = ""
    for char in raw:
        before = f.reset_count
        delta = f.feed(char)
        if f.reset_count != before:
            rendered = ""
        rendered += delta
    before = f.reset_count
    delta = f.feed("", True)
    if f.reset_count != before:
        rendered = ""
    rendered += delta
    assert rendered.strip() == expected


def test_tool_schema_and_runtime_rules_have_reserved_context_space():
    from im.context import estimate
    from im.providers.search_policy import TOOLS, SEARCH_RULES
    import json

    overhead = estimate(json.dumps(TOOLS))
    messages, _, budget = build_context(
        "PERSONALITY",
        [],
        sum((pair(i, "text" * 200) for i in range(20)), []),
        "question",
        [],
        8192,
        512,
        application_rules=SEARCH_RULES,
        overhead_tokens=overhead,
    )
    assert SEARCH_RULES in messages[0]["content"]
    assert budget["estimated_input_tokens"] <= budget["input_limit"] <= 7000
    assert (
        sum(estimate(m["content"]) for m in messages) + overhead
        <= budget["input_limit"]
    )


def test_full_history_moves_in_blocks_and_preserves_recent_pair():
    starts = []
    for n in range(30, 38):
        messages, _, budget = build_context(
            "Echo",
            [],
            sum((pair(i, "x" * 150) for i in range(n)), []),
            "hi",
            [],
            4096,
            512,
        )
        first = int(messages[1]["content"].split()[0])
        starts.append(first)
        assert first % 4 == 0
        assert str(n - 1) + " " in messages[-3]["content"]
        assert budget["estimated_input_tokens"] <= budget["input_limit"]
    assert len(set(starts)) <= 3


def test_estimator_retains_extra_allowance_for_non_ascii_text():
    assert estimate("a" * 300) == 112
    assert estimate("界" * 100) == 162
    assert estimate("a" * 300 + "界" * 100) == 262
