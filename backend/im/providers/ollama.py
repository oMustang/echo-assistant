import json
import httpx
from ..config import OLLAMA


class Ollama:
    async def inspect(self, model):
        async with httpx.AsyncClient(base_url=OLLAMA, trust_env=False, timeout=8) as c:
            r = await c.post("/api/show", json={"model": model})
            r.raise_for_status()
            return r.json()

    async def stream(self, model, messages, settings, tools=None):
        async with httpx.AsyncClient(
            base_url=OLLAMA, trust_env=False, timeout=httpx.Timeout(180, connect=5)
        ) as c:
            async with c.stream(
                "POST",
                "/api/chat",
                json={
                    "model": model,
                    "messages": messages,
                    "think": False,
                    "stream": True,
                    **({"tools": tools} if tools else {}),
                    "options": {
                        "num_ctx": settings["num_ctx"],
                        "num_predict": settings["max_tokens"],
                        **{k: settings[k] for k in ("seed", "temperature") if k in settings},
                    },
                },
            ) as r:
                r.raise_for_status()
                async for line in r.aiter_lines():
                    if line:
                        item = json.loads(line)
                        if item.get("error"):
                            raise RuntimeError(item["error"])
                        yield item

    async def decide_search(self, model, messages, settings):
        from .search_policy import DECISION_SCHEMA

        # No hosted router and no second model. Personality remains stored unchanged.
        decision_messages = [dict(m) for m in messages]
        decision_messages[0][
            "content"
        ] += "\nFor this planning request only, return exactly a JSON object with search (boolean) and query (short standalone string, empty if no search). Do not answer the user in this request. This chooses retrieval, not model thinking."
        async with httpx.AsyncClient(
            base_url=OLLAMA, trust_env=False, timeout=httpx.Timeout(60, connect=5)
        ) as c:
            r = await c.post(
                "/api/chat",
                json={
                    "model": model,
                    "messages": decision_messages,
                    "think": False,
                    "stream": False,
                    "format": DECISION_SCHEMA,
                    "options": {"num_ctx": settings["num_ctx"], "num_predict": 128},
                },
            )
            r.raise_for_status()
            value = r.json()
            if value.get("error"):
                raise RuntimeError(value["error"])
            if not value.get("done") or value.get("done_reason") == "length":
                raise ValueError(
                    "The local search decision did not finish. Retry or choose Search off."
                )
            return value
