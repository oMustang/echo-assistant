"""Native llama.cpp chat/SSE adapter. No Ollama request or response assumptions."""
import hashlib
import json
import httpx
from .base import Event
from ..config import LLAMACPP


async def sse_data(response):
    # httpx's incremental UTF-8 decoder handles codepoints split across reads.
    data = []
    async for line in response.aiter_lines():
        if not line:
            if data:
                yield "\n".join(data)
                data = []
        elif line.startswith("data:"):
            data.append(line[5:].lstrip(" "))
    if data:
        yield "\n".join(data)


def normalize_usage(usage, timings):
    cached = timings.get("cache_n")
    if cached is None:
        cached = usage.get("prompt_tokens_details", {}).get("cached_tokens")
    evaluated = timings.get("prompt_n")
    total = usage.get("prompt_tokens")
    if total is None and evaluated is not None and cached is not None:
        total = evaluated + cached
    return {"input_tokens": total, "evaluated_tokens": evaluated,
            "cached_tokens": cached,
            "output_tokens": usage.get("completion_tokens", timings.get("predicted_n")),
            "reasoning_tokens": usage.get("completion_tokens_details", {}).get("reasoning_tokens"),
            "cache_status": ("unsupported telemetry" if cached is None else
                             "observed reuse" if cached > 0 else "observed miss")}


class LlamaCpp:
    capabilities = frozenset({"completion", "streaming", "cancellation", "template", "tokenize", "structured_intent", "structured_answer", "native_tools"})

    def __init__(self, url=LLAMACPP, transport=None):
        self.url = url
        self.transport = transport

    def client(self):
        return httpx.AsyncClient(base_url=self.url, transport=self.transport,
                                 trust_env=False, timeout=httpx.Timeout(180, connect=5))

    async def inspect(self, model):
        async with self.client() as client:
            r = await client.get("/health")
            r.raise_for_status()
            r = await client.get("/v1/models")
            r.raise_for_status()
            ids = [m["id"] for m in r.json().get("data", [])]
            if model not in ids:
                raise ValueError(f"llama.cpp does not serve {model!r}; available: {ids}")
            r = await client.get("/props")
            r.raise_for_status()
            props = r.json()
            template = props.get("chat_template", "")
            return {"runtime": "llamacpp", "model": model,
                    "capabilities": sorted(self.capabilities), "template": template,
                    "template_sha256": hashlib.sha256(template.encode()).hexdigest(),
                    "context": props.get("default_generation_settings", {}).get("n_ctx"),
                    "system": ""}

    async def render_tokens(self, messages, tools=None):
        async with self.client() as client:
            r = await client.post("/apply-template", json={"messages": messages,
                **({"tools": tools} if tools else {}),
                "add_generation_prompt": True, "chat_template_kwargs": {"enable_thinking": False}})
            r.raise_for_status()
            prompt = r.json()["prompt"]
            r = await client.post("/tokenize", json={"content": prompt,
                                   "add_special": False, "parse_special": True})
            r.raise_for_status()
            return prompt, r.json()["tokens"]

    async def fit_context(self, messages, settings):
        if settings["num_ctx"] not in (4096, 8192, 16384, 32768, 65536):
            raise ValueError("Unsupported llama.cpp context capacity")
        messages = list(messages)
        retired = 0
        while True:
            prompt, tokens = await self.render_tokens(messages, settings["_tools"]) if settings.get("_tools") else await self.render_tokens(messages)
            if len(tokens) + settings["max_tokens"] + 64 <= settings["num_ctx"]:
                self.last_rendered = (prompt, tokens)
                return messages, {"rendered_input_tokens": len(tokens),
                                  "tokenizer_retired_turns": retired}
            current_user = max(i for i, m in enumerate(messages) if m['role'] == 'user')
            starts = [i for i in range(1, current_user) if messages[i]['role'] == 'user']
            if not starts:
                raise ValueError("The saved personality and current question exceed the native token budget. Shorten the message or preferences.")
            count = min(4, len(starts))
            end = starts[count] if count < len(starts) else current_user
            del messages[1:end]
            retired += count

    async def stream(self, model, messages, settings, tools=None):
        payload = {"model": model, "messages": messages, "stream": True,
                   "stream_options": {"include_usage": True},
                   "max_tokens": settings["max_tokens"], "cache_prompt": True,
                   "chat_template_kwargs": {"enable_thinking": False},
                   **{k: settings[k] for k in ("temperature", "seed") if k in settings}}
        if "_response_format" in settings:
            payload["response_format"] = settings["_response_format"]
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = settings.get("_tool_choice", "auto")
        usage, timings, calls = {}, {}, {}
        reason = request_id = None
        finished = False
        tool_started = False
        async with self.client() as client:
            async with client.stream("POST", "/v1/chat/completions", json=payload) as response:
                response.raise_for_status()
                async for data in sse_data(response):
                    if data == "[DONE]":
                        break
                    item = json.loads(data)
                    if item.get("error"):
                        raise RuntimeError(str(item["error"]))
                    request_id = item.get("id", request_id)
                    if item.get("usage"):
                        usage.update(item["usage"])
                    if item.get("timings"):
                        timings.update(item["timings"])
                    for choice in item.get("choices", []):
                        if choice.get("index", 0) != 0:
                            continue
                        delta = choice.get("delta", {})
                        if delta.get('tool_calls') and not tool_started:
                            tool_started = True
                            yield Event(tool_started=True, request_id=request_id)
                        for call in delta.get("tool_calls", []):
                            saved = calls.setdefault(call["index"], {"id": "", "type": "function",
                                "function": {"name": "", "arguments": ""}})
                            if call.get("id"):
                                saved["id"] = call["id"]
                            function = call.get("function", {})
                            for key in ("name", "arguments"):
                                saved["function"][key] += function.get(key, "")
                        if delta.get("content") or delta.get("reasoning_content"):
                            yield Event(content=delta.get("content") or "",
                                        reasoning=delta.get("reasoning_content") or "",
                                        request_id=request_id)
                        if choice.get("finish_reason"):
                            reason = choice["finish_reason"]
                            finished = True
        if not finished:
            raise RuntimeError("llama.cpp closed the stream without a finish reason; reply is incomplete")
        if reason not in ("stop", "length", "tool_calls"):
            raise RuntimeError(f"llama.cpp ended the reply: {reason}")
        yield Event(terminal=True, finish_reason=reason,
                    tool_calls=[calls[i] for i in sorted(calls)],
                    usage=normalize_usage(usage, timings), request_id=request_id,
                    timings={"prefill_seconds": timings["prompt_ms"] / 1000 if "prompt_ms" in timings else None,
                             "decode_seconds": timings["predicted_ms"] / 1000 if "predicted_ms" in timings else None,
                             "native": timings})
