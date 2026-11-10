import importlib.util
from pathlib import Path
import httpx, pytest

spec = importlib.util.spec_from_file_location(
    "search_probe", Path(__file__).parents[1] / "scripts/search_probe.py"
)
probe_module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(probe_module)


def test_startup_disconnect_is_retried():
    count = 0

    def handler(request):
        nonlocal count
        count += 1
        if count == 1:
            raise httpx.RemoteProtocolError(
                "Server disconnected without sending a response."
            )
        return httpx.Response(200, json={"results": [{"url": "https://example.com"}]})

    with httpx.Client(
        base_url="http://127.0.0.1:8888", transport=httpx.MockTransport(handler)
    ) as client:
        probe_module.probe(client, sleep=lambda _: None)
    assert count == 3


def test_json_forbidden_is_not_retried_forever():
    def handler(request):
        return httpx.Response(403)

    with httpx.Client(
        base_url="http://127.0.0.1:8888", transport=httpx.MockTransport(handler)
    ) as client:
        with pytest.raises(httpx.HTTPStatusError):
            probe_module.probe(client, sleep=lambda _: None)
