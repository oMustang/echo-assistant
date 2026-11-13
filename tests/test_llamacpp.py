import asyncio
import json
import httpx
import pytest
from im.providers.base import Event
from im.providers.llamacpp import LlamaCpp, normalize_usage
from im.providers.factory import provider


def settings(**extra):
    return {"runtime": "llamacpp", "num_ctx": 4096, "max_tokens": 512, **extra}


def frame(item):
    return "data: " + json.dumps(item, ensure_ascii=False) + "\n\n"


class ByteStream(httpx.AsyncByteStream):
    def __init__(self, data, block=False):
        self.data = data.encode()
        self.closed = False
        self.block = block

    async def __aiter__(self):
        for byte in self.data:
            yield bytes([byte])
        if self.block:
            await asyncio.Event().wait()

    async def aclose(self):
        self.closed = True


async def test_sse_utf8_reasoning_and_actual_usage():
    requests = []
    raw = ByteStream(": heartbeat\n\n" + frame({"id": "req-1", "choices": [{"delta": {
        "content": "héllo 🍵", "reasoning_content": "hidden"}}]}) +
        frame({"choices": [{"delta": {}, "finish_reason": "stop"}]}) +
        frame({"choices": [], "usage": {"prompt_tokens": 100, "completion_tokens": 5},
               "timings": {"cache_n": 80, "prompt_n": 20, "prompt_ms": 123,
                           "predicted_ms": 250, "predicted_n": 5}}) + "data: [DONE]\n\n")

    async def respond(request):
        requests.append(json.loads(request.content))
        return httpx.Response(200, stream=raw)

    model = LlamaCpp(transport=httpx.MockTransport(respond))
    events = [e async for e in model.stream("echo", [{"role": "user", "content": "hi"}], settings())]
    assert events[0].content == "héllo 🍵" and events[0].reasoning == "hidden"
    final = events[-1]
    assert final.terminal and final.request_id == "req-1"
    assert final.usage["evaluated_tokens"] == 20 and final.usage["cached_tokens"] == 80
    assert final.usage["cache_status"] == "observed reuse"
    assert final.timings["prefill_seconds"] == .123
    assert requests[0]["chat_template_kwargs"] == {"enable_thinking": False}
    assert "temperature" not in requests[0] and "options" not in requests[0]
    assert raw.closed


@pytest.mark.parametrize("data, error", [
    ("data: {bad json}\n\n", "Expecting"),
    (frame({"choices": [{"delta": {"content": "partial"}}]}) + "data: [DONE]\n\n", "without a finish"),
    (frame({"error": {"message": "out of memory"}}), "out of memory"),
    (frame({"choices": [{"finish_reason": "content_filter"}]}), "content_filter"),
])
async def test_failures_never_look_successful(data, error):
    async def respond(request):
        return httpx.Response(200, text=data)
    with pytest.raises((ValueError, RuntimeError), match=error):
        _ = [e async for e in LlamaCpp(transport=httpx.MockTransport(respond)).stream("echo", [], settings())]


async def test_finish_without_usage_is_honest_and_length_is_preserved():
    async def respond(request):
        return httpx.Response(200, text=frame({"choices": [{"finish_reason": "length"}]}))
    events = [e async for e in LlamaCpp(transport=httpx.MockTransport(respond)).stream("echo", [], settings())]
    assert events[-1].finish_reason == "length"
    assert events[-1].usage["cache_status"] == "unsupported telemetry"
    assert events[-1].usage["output_tokens"] is None


async def test_cancellation_closes_http_stream():
    raw = ByteStream(frame({"choices": [{"delta": {"content": "hello"}}]}), block=True)
    started = asyncio.Event()
    async def respond(request):
        return httpx.Response(200, stream=raw)
    async def consume():
        async for item in LlamaCpp(transport=httpx.MockTransport(respond)).stream("echo", [], settings()):
            started.set()
    task = asyncio.create_task(consume())
    await asyncio.wait_for(started.wait(), 1)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert raw.closed


async def test_split_tool_arguments_assembled_once():
    async def respond(request):
        return httpx.Response(200, text="".join([
            frame({"choices": [{"delta": {"tool_calls": [{"index": 0, "id": "call-1", "function": {"name": "web_search", "arguments": '{"qu'}}]}}]}),
            frame({"choices": [{"delta": {"tool_calls": [{"index": 0, "function": {"arguments": 'ery":"rain"}'}}]}, "finish_reason": "tool_calls"}]}),
            "data: [DONE]\n\n"]))
    events = [e async for e in LlamaCpp(transport=httpx.MockTransport(respond)).stream("echo", [], settings())]
    assert events[-1].tool_calls[0]["function"] == {"name": "web_search", "arguments": '{"query":"rain"}'}


def test_missing_cache_is_not_inferred_from_timing_or_totals():
    assert normalize_usage({"prompt_tokens": 100}, {"prompt_n": 10})["cached_tokens"] is None
    assert normalize_usage({}, {"prompt_n": 10, "cache_n": 0})["cache_status"] == "observed miss"


def test_provider_choice_has_no_automatic_fallback():
    assert isinstance(provider(settings()), LlamaCpp)
    with pytest.raises(ValueError):
        provider({"runtime": "unknown"})


def test_bridge_preserves_unknown_usage_and_converts_units():
    chunk = Event(terminal=True, finish_reason="stop", timings={"prefill_seconds": .5}).application_chunk()
    assert "prompt_eval_cached_count" not in chunk and chunk["prompt_eval_count"] is None
    assert chunk["prompt_eval_duration"] == 500_000_000


async def test_template_and_tokenizer_use_same_non_thinking_policy():
    requests = []
    async def respond(request):
        data = json.loads(request.content)
        requests.append((request.url.path, data))
        return httpx.Response(200, json={"prompt": "<native>hello"} if request.url.path == "/apply-template" else {"tokens": [1, 2, 3]})
    prompt, tokens = await LlamaCpp(transport=httpx.MockTransport(respond)).render_tokens([{"role": "user", "content": "hello"}])
    assert tokens == [1, 2, 3] and prompt == "<native>hello"
    assert requests[0][1]["chat_template_kwargs"]["enable_thinking"] is False
    assert requests[1][1]["parse_special"] is True


async def test_native_token_budget_rolls_over_pairs_and_preserves_current_packet():
    model = LlamaCpp()
    seen = []
    async def render(messages):
        seen.append(list(messages))
        return "rendered", list(range(4000 if len(messages) > 2 else 100))
    model.render_tokens = render
    messages = [{"role": "system", "content": "ORIGINAL PERSONALITY"}]
    for i in range(3):
        messages += [{"role": "user", "content": f"packet-{i}"}, {"role": "assistant", "content": f"reply-{i}"}]
    messages += [{"role": "user", "content": "CURRENT EVIDENCE AND QUESTION"}]
    fitted, budget = await model.fit_context(messages, settings())
    assert fitted == [messages[0], messages[-1]]
    assert budget == {"rendered_input_tokens": 100, "tokenizer_retired_turns": 3}
    assert len(messages) == 8 and model.last_rendered[1] == list(range(100))


async def test_oversized_current_question_rejected_without_truncation():
    model = LlamaCpp()
    async def render(messages):
        return "exact", list(range(5000))
    model.render_tokens = render
    with pytest.raises(ValueError, match="exceed the native token budget"):
        await model.fit_context([{"role": "system", "content": "style"}, {"role": "user", "content": "question"}], settings())
