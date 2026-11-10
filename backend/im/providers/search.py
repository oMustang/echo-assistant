import asyncio, ipaddress, re, socket, html, time
from collections import OrderedDict
from datetime import datetime, timezone
from urllib.parse import urlsplit, urlunsplit, urljoin, parse_qsl, urlencode
import httpx, trafilatura
from ..config import SEARCH


async def public_target(url):
    u = urlsplit(url)
    if u.scheme not in ("http", "https") or not u.hostname or u.username or u.password:
        raise ValueError("Only public HTTP(S) URLs without credentials are allowed")
    if u.port not in (None, 80, 443):
        raise ValueError("Nonstandard port blocked")
    answers = await asyncio.get_running_loop().getaddrinfo(
        u.hostname,
        u.port or (443 if u.scheme == "https" else 80),
        type=socket.SOCK_STREAM,
    )
    ips = list(dict.fromkeys(a[4][0] for a in answers))
    if not ips or any(
        not ipaddress.ip_address(ip).is_global or ipaddress.ip_address(ip).is_multicast
        for ip in ips
    ):
        raise ValueError("Private or reserved address blocked")
    return ips[0]


async def read_page(url):
    # Connect to validated IP, pinning DNS even across rebinding. TLS still verifies original hostname.
    async with httpx.AsyncClient(
        trust_env=False, timeout=3, follow_redirects=False
    ) as c:
        for _ in range(4):
            ip = await public_target(url)
            original = httpx.URL(url)
            target = original.copy_with(host=ip)
            async with c.stream(
                "GET",
                target,
                headers={
                    "Host": original.netloc.decode(),
                    "User-Agent": "InnerMonologue/0.1 (local page reader)",
                },
                extensions={"sni_hostname": original.host},
            ) as r:
                if r.is_redirect:
                    url = urljoin(url, r.headers.get("location", ""))
                    continue
                r.raise_for_status()
                mime = r.headers.get("content-type", "").split(";")[0].lower()
                if mime not in ("text/html", "application/xhtml+xml", "text/plain"):
                    raise ValueError("Unsupported page type")
                raw = bytearray()
                async for chunk in r.aiter_bytes():
                    raw.extend(chunk)
                    if len(raw) > 1_000_000:
                        raise ValueError("Page exceeds 1MB limit")
                text = raw.decode(r.encoding or "utf-8", errors="replace")
                if mime != "text/plain":
                    text = await asyncio.to_thread(
                        trafilatura.extract,
                        text,
                        include_comments=False,
                        include_tables=False,
                    )
                if not text:
                    raise ValueError("No readable page text")
                return text[:100000]
        raise ValueError("Too many redirects")


def passages(text, query):
    terms = set(re.findall(r"\w{3,}", query.lower()))
    chunks = [text[i : i + 900] for i in range(0, len(text), 900)]
    ranked = sorted(
        enumerate(chunks),
        key=lambda p: sum(p[1].lower().count(t) for t in terms),
        reverse=True,
    )[:2]
    return "\n".join(p[1] for p in sorted(ranked))[:1800]


STOPWORDS = set(
    "the a an and or for to in of is are it i me my you your can could please what which where find tell about some".split()
)


def terms(text):
    return set(re.findall(r"[a-z0-9]{2,}", text.lower())) - STOPWORDS


def rank_results(items, query):
    wanted = terms(query)
    ranked = []
    seen = set()
    for index, item in enumerate(items[:30]):
        try:
            u = urlsplit(item.get("url", ""))
            if (
                u.scheme not in ("http", "https")
                or not u.hostname
                or u.username
                or u.password
                or u.port not in (None, 80, 443)
            ):
                continue
        except (ValueError, TypeError):
            continue
        cleanquery = urlencode(
            [
                (k, v)
                for k, v in parse_qsl(u.query, keep_blank_values=True)
                if not k.lower().startswith("utm_") and k not in ("fbclid", "gclid")
            ]
        )
        url = urlunsplit((u.scheme, u.netloc.lower(), u.path, cleanquery, ""))
        if url in seen:
            continue
        seen.add(url)
        title = html.unescape(
            re.sub(r"<[^>]*>", "", str(item.get("title") or u.hostname))
        )[:240]
        snippet = html.unescape(re.sub(r"<[^>]*>", "", str(item.get("content") or "")))[
            :1400
        ]
        title_hits = len(wanted & terms(title))
        body_hits = len(wanted & terms(snippet + " " + u.path))
        overlap = title_hits + body_hits
        if wanted and len(wanted & terms(title + " " + snippet + " " + u.path)) < (
            2 if len(wanted) >= 3 else 1
        ):
            continue
        official = u.hostname.endswith((".gov", ".edu")) or ".gov." in u.hostname
        # Relevance dominates authority; this is ranking, not factual verification.
        score = (
            title_hits * 4
            + body_hits * 2
            + (2 if official and overlap else 0)
            + 1 / (index + 1)
        )
        if u.hostname in ("pinterest.com", "www.pinterest.com", "www.tiktok.com"):
            score -= 4
        ranked.append(
            (
                score,
                {
                    "url": url,
                    "title": title,
                    "excerpt": snippet,
                    "snippet_only": True,
                    "retrieved": datetime.now(timezone.utc).isoformat(),
                },
            )
        )
    return [row for _, row in sorted(ranked, key=lambda x: x[0], reverse=True)]


class Search:
    def __init__(self):
        self.cache = OrderedDict()
        self.pages = OrderedDict()

    @staticmethod
    def cached(cache, key):
        row = cache.get(key)
        if row and time.monotonic() - row[0] < 120:
            cache.move_to_end(key)
            return row[1]
        cache.pop(key, None)
        return None

    @staticmethod
    def remember(cache, key, value, limit):
        cache[key] = (time.monotonic(), value)
        cache.move_to_end(key)
        while len(cache) > limit:
            cache.popitem(last=False)

    async def discover(self, query):
        key = " ".join(query.lower().split())
        cached = self.cached(self.cache, key)
        if cached is not None:
            return [dict(s) for s in cached]
        async with asyncio.timeout(6):
            async with httpx.AsyncClient(
                base_url=SEARCH, trust_env=False, timeout=4
            ) as c:
                r = await c.get(
                    "/search",
                    params={
                        "q": query,
                        "format": "json",
                        "categories": "general",
                        "language": "en-US",
                    },
                )
                r.raise_for_status()
                payload = r.json()
                raw = payload.get("results", [])
                # A successful HTTP response can still contain no results when
                # default upstreams are suspended/CAPTCHA blocked. Same query,
                # same overall deadline, explicit alternate upstream.
                if not raw and payload.get("unresponsive_engines"):
                    r = await c.get("/search", params={
                        "q": query, "format": "json", "categories": "general",
                        "language": "en-US", "engines": "bing",
                    })
                    r.raise_for_status()
                    raw = r.json().get("results", [])
            candidates = rank_results(raw, query)[:12]

            async def allowed(s):
                try:
                    async with asyncio.timeout(1.2):
                        await public_target(s["url"])
                    return s
                except Exception:
                    return None

            checked = await asyncio.gather(*(allowed(s) for s in candidates))
        result = []
        hosts = {}
        for s in checked:
            if s is None:
                continue
            host = urlsplit(s["url"]).hostname
            if hosts.get(host, 0) >= 2:
                continue
            hosts[host] = hosts.get(host, 0) + 1
            result.append(s | {"number": len(result) + 1})
            if len(result) == 4:
                break
        if not result:
            raise ValueError(
                "Search returned no relevant public results. Try a more specific query or ask for a general answer without live details."
            )
        self.remember(self.cache, key, result, 32)
        return [dict(s) for s in result]

    async def enrich(self, sources, query):
        async def one(s):
            try:
                async with asyncio.timeout(1.5):
                    text = self.cached(self.pages, s["url"])
                    if text is None:
                        text = await read_page(s["url"])
                        self.remember(self.pages, s["url"], text, 12)
                    excerpt = passages(text, query)
                    if not (terms(excerpt) & terms(query)):
                        return s
                    s = s | {"excerpt": excerpt, "snippet_only": False}
            except Exception:
                pass
            return s

        first = await asyncio.gather(*(one(s) for s in sources[:2]))
        return first + sources[2:]
