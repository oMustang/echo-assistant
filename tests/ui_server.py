"""Explicit deterministic provider fixture for browser tests; never used by normal startup."""

import asyncio, os
from pathlib import Path
import uvicorn
from im.app import create_app
from test_app import FakeOllama, FakeSearch


class SlowOllama(FakeOllama):
    async def stream(self, model, messages, settings, tools=None):
        text = messages[-1]["content"]
        if tools and text == "Automatic Seattle Sunday hours?":
            yield {
                "message": {
                    "tool_calls": [
                        {
                            "function": {
                                "name": "web_search",
                                "arguments": {"query": "Seattle Sunday course hours"},
                            }
                        }
                    ]
                }
            }
            yield {"done": True, "done_reason": "stop"}
        elif text == "slow test":
            yield {"message": {"content": "A partial answer "}}
            await asyncio.sleep(30)
            yield {"message": {"content": "completed"}}
            yield {"done": True, "done_reason": "stop"}
        elif text == "orphan marker test":
            yield {"message": {"content": "draft reply"}}
            await asyncio.sleep(0.15)
            for chunk in ["</thi", "nk>", "final answer only"]:
                yield {"message": {"content": chunk}}
            yield {"done": True, "done_reason": "stop"}
        else:
            yield {
                "message": {
                    "content": "hey, here’s the answer. Seattle courses [1]. Unknown citation [99].\n\n**A useful thought.**"
                }
            }
            yield {
                "done": True,
                "done_reason": "stop",
                "prompt_eval_count": 87,
                "eval_count": 20,
            }


app = create_app(Path(os.environ["IM_DATA_DIR"]), SlowOllama(), FakeSearch())
uvicorn.run(app, host="127.0.0.1", port=8765)
