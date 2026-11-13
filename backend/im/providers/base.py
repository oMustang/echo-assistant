"""Runtime-neutral inference events; cancellation closes the active HTTP stream."""
from dataclasses import dataclass, field
from typing import AsyncIterator, Protocol


@dataclass
class Event:
    tool_started: bool = False
    content: str = ""
    reasoning: str = ""
    tool_calls: list = field(default_factory=list)
    terminal: bool = False
    finish_reason: str | None = None
    usage: dict = field(default_factory=dict)
    timings: dict = field(default_factory=dict)
    request_id: str | None = None
    delivery: str = 'neutral'

    def application_chunk(self):
        """Bridge to the existing app event contract, outside the provider."""
        chunk = {"message": {"content": self.content, "thinking": self.reasoning,
                             "tool_calls": self.tool_calls}}
        if self.terminal:
            chunk.update(done=True, done_reason=self.finish_reason,
                         usage=self.usage, provider_timings=self.timings,
                         request_id=self.request_id,
                         prompt_eval_count=self.usage.get("input_tokens"),
                         eval_count=self.usage.get("output_tokens"))
            if self.usage.get("cached_tokens") is not None:
                chunk["prompt_eval_cached_count"] = self.usage["cached_tokens"]
            for source, target in (("prefill_seconds", "prompt_eval_duration"),
                                   ("decode_seconds", "eval_duration")):
                if self.timings.get(source) is not None:
                    chunk[target] = self.timings[source] * 1e9
        return chunk


class Provider(Protocol):
    capabilities: frozenset[str]

    async def inspect(self, model: str) -> dict: ...
    def stream(self, model: str, messages: list, settings: dict,
               tools: list | None = None) -> AsyncIterator[Event]: ...
