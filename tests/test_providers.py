import asyncio, json, socket
import httpx, pytest
from im.providers.search import public_target, read_page, passages
from im.providers.ollama import Ollama


@pytest.mark.parametrize(
    "url",
    [
        "file:///etc/passwd",
        "http://user:pass@example.com",
        "http://127.0.0.1",
        "http://10.0.0.1",
        "http://169.254.169.254/metadata",
        "http://[::1]",
        "http://192.168.1.1",
        "http://224.0.0.1",
        "http://example.com:8080",
    ],
)
async def test_private_targets_blocked(url):
    with pytest.raises(ValueError):
        await public_target(url)


async def test_dns_mixed_public_and_private_rejected(monkeypatch):
    loop = asyncio.get_running_loop()

    async def resolve(*a, **k):
        return [
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 80)),
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 80)),
        ]

    monkeypatch.setattr(loop, "getaddrinfo", resolve)
    with pytest.raises(ValueError):
        await public_target("https://example.com")


async def test_reader_pins_ip_and_validates_redirects(monkeypatch):
    import im.providers.search as search

    original = httpx.AsyncClient
    requests = []

    async def target(url):
        if "private" in url:
            raise ValueError("Private blocked")
        return "93.184.216.34"

    async def handler(request):
        requests.append(request)
        return httpx.Response(
            302, headers={"location": "http://private.example/secret"}, request=request
        )

    monkeypatch.setattr(search, "public_target", target)
    monkeypatch.setattr(
        search.httpx,
        "AsyncClient",
        lambda **kw: original(transport=httpx.MockTransport(handler), **kw),
    )
    with pytest.raises(ValueError, match="Private"):
        await read_page("https://example.com/page")
    assert requests[0].url.host == "93.184.216.34"
    assert (
        requests[0].headers["host"] == "example.com"
        and requests[0].extensions["sni_hostname"] == "example.com"
    )


async def test_ollama_think_false_top_level_and_no_sampling_override(monkeypatch):
    import im.providers.ollama as ollama

    original = httpx.AsyncClient
    requests = []

    async def handler(request):
        requests.append(json.loads(request.content))
        return httpx.Response(200, text='{"message":{"content":"hi"}}\n{"done":true}\n')

    monkeypatch.setattr(
        ollama.httpx,
        "AsyncClient",
        lambda **kw: original(transport=httpx.MockTransport(handler), **kw),
    )
    chunks = [
        x
        async for x in Ollama().stream(
            "echo",
            [{"role": "system", "content": "personality"}],
            {"num_ctx": 8192, "max_tokens": 512},
        )
    ]
    assert chunks[-1]["done"]
    assert (
        requests[0]["think"] is False
        and "think" not in requests[0]["options"]
        and "temperature" not in requests[0]["options"]
    )


def test_passage_selection():
    text = "unrelated " * 200 + "Seattle golf course facts. " * 100
    assert (
        "Seattle golf" in passages(text, "Seattle golf")
        and len(passages(text, "Seattle golf")) <= 6000
    )


async def test_search_discovery_deduplicates_and_excludes_private_results(monkeypatch):
    import im.providers.search as search

    original = httpx.AsyncClient

    async def target(url):
        if "127.0.0.1" in url:
            raise ValueError("Private blocked")
        return "93.184.216.34"

    async def handler(request):
        assert request.url.params["format"] == "json"
        return httpx.Response(
            200,
            json={
                "results": [
                    {
                        "url": "https://example.com/a#one",
                        "title": "Seattle course",
                        "content": "Seattle snippet",
                    },
                    {"url": "https://example.com/a#two", "title": "duplicate"},
                    {"url": "http://127.0.0.1/private", "title": "private"},
                    {"url": "javascript:alert(1)", "title": "bad"},
                ]
            },
        )

    monkeypatch.setattr(search, "public_target", target)
    monkeypatch.setattr(
        search.httpx,
        "AsyncClient",
        lambda **kw: original(transport=httpx.MockTransport(handler), **kw),
    )
    sources = await search.Search().discover("Seattle")
    assert len(sources) == 1 and sources[0]["url"] == "https://example.com/a"
    assert sources[0]["snippet_only"]


@pytest.mark.parametrize(
    "content,headers,error",
    [
        (b"file", {"content-type": "application/octet-stream"}, "Unsupported"),
        (b"x" * 1_000_001, {"content-type": "text/plain"}, "1MB"),
    ],
)
async def test_page_mime_and_size_limits(monkeypatch, content, headers, error):
    import im.providers.search as search

    original = httpx.AsyncClient

    async def target(url):
        return "93.184.216.34"

    async def handler(request):
        return httpx.Response(200, content=content, headers=headers)

    monkeypatch.setattr(search, "public_target", target)
    monkeypatch.setattr(
        search.httpx,
        "AsyncClient",
        lambda **kw: original(transport=httpx.MockTransport(handler), **kw),
    )
    with pytest.raises(ValueError, match=error):
        await search.read_page("https://example.com")


async def test_failed_page_read_keeps_labeled_snippet(monkeypatch):
    import im.providers.search as search

    async def fail(url):
        raise TimeoutError("blocked")

    monkeypatch.setattr(search, "read_page", fail)
    source = {
        "number": 1,
        "url": "https://example.com",
        "excerpt": "snippet evidence",
        "snippet_only": True,
    }
    result = await search.Search().enrich([source], "query")
    assert result == [source | {'page_error': 'TimeoutError'}]


async def test_native_tool_payload_and_structured_fallback_keep_thinking_off(
    monkeypatch,
):
    import im.providers.ollama as ollama
    from im.providers.search_policy import TOOLS

    original = httpx.AsyncClient
    requests = []

    async def handler(request):
        body = json.loads(request.content)
        requests.append(body)
        if body["stream"]:
            return httpx.Response(200, text='{"done":true}\n')
        return httpx.Response(
            200,
            json={"done": True, "message": {"content": '{"search":false,"query":""}'}},
        )

    monkeypatch.setattr(
        ollama.httpx,
        "AsyncClient",
        lambda **kw: original(transport=httpx.MockTransport(handler), **kw),
    )
    provider = Ollama()
    settings = {"num_ctx": 8192, "max_tokens": 512}
    async for _ in provider.stream(
        "echo", [{"role": "system", "content": "personality"}], settings, tools=TOOLS
    ):
        pass
    await provider.decide_search(
        "echo",
        [
            {"role": "system", "content": "personality"},
            {"role": "user", "content": "hi"},
        ],
        settings,
    )
    assert requests[0]["tools"] == TOOLS and "format" in requests[1]
    assert all(
        x["think"] is False and "temperature" not in x["options"] for x in requests
    )


def test_relevance_outweighs_authority_and_irrelevant_pages_are_excluded():
    from im.providers.search import rank_results

    items = [
        {
            "url": "https://seattle.gov/housing",
            "title": "Seattle housing policy",
            "content": "Housing policy",
        },
        {
            "url": "https://example.com/golf",
            "title": "Seattle golf course Sunday hours",
            "content": "Golf course hours",
        },
        {
            "url": "https://example.org/cats",
            "title": "Cute cats",
            "content": "Cats playing",
        },
    ]
    rows = rank_results(items, "Seattle golf course Sunday hours")
    assert rows[0]["url"] == "https://example.com/golf"
    assert not any("/cats" in x["url"] for x in rows)


async def test_search_cache_reuses_result_without_second_engine_request(monkeypatch):
    import im.providers.search as search

    original = httpx.AsyncClient
    count = 0

    async def target(url):
        return "93.184.216.34"

    async def handler(request):
        nonlocal count
        count += 1
        return httpx.Response(
            200,
            json={
                "results": [
                    {
                        "url": "https://example.com/golf",
                        "title": "Seattle golf courses",
                        "content": "Seattle golf",
                    }
                ]
            },
        )

    monkeypatch.setattr(search, "public_target", target)
    monkeypatch.setattr(
        search.httpx,
        "AsyncClient",
        lambda **kw: original(transport=httpx.MockTransport(handler), **kw),
    )
    provider = search.Search()
    first = await provider.discover("Seattle golf")
    second = await provider.discover("  Seattle   golf ")
    assert count == 1 and first == second and first is not second


async def test_page_reads_are_parallel_cover_four_and_cached(monkeypatch):
    import im.providers.search as search

    started = []
    both = asyncio.Event()

    async def read(url):
        started.append(url)
        if len(started) == 2:
            both.set()
        await both.wait()
        return "Seattle golf course hours and facts"

    monkeypatch.setattr(search, "read_page", read)
    sources = [
        {
            "number": i,
            "url": f"https://example.com/{i}",
            "excerpt": "Seattle snippet",
            "snippet_only": True,
        }
        for i in range(1, 5)
    ]
    provider = search.Search()
    first = await asyncio.wait_for(provider.enrich(sources, "Seattle golf"), 1)
    second = await provider.enrich(sources, "Seattle golf")
    assert (
        len(started) == 4
        and not first[0]["snippet_only"]
        and not first[1]["snippet_only"]
        and not first[2]["snippet_only"]
        and not first[3]["snippet_only"]
    )
    assert first == second


async def test_slow_pages_are_cancelled_and_keep_labeled_snippets(monkeypatch):
    import im.providers.search as search

    stopped = asyncio.Event()

    async def blocked(url):
        try:
            await asyncio.Event().wait()
        finally:
            stopped.set()

    monkeypatch.setattr(search, "read_page", blocked)
    source = {
        "number": 1,
        "url": "https://example.com",
        "excerpt": "Seattle golf snippet",
        "snippet_only": True,
    }
    result = await asyncio.wait_for(
        search.Search().enrich([source], "Seattle golf"), 4.5
    )
    assert stopped.is_set() and result == [source | {'page_error': 'TimeoutError'}]
