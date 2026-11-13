import asyncio, ipaddress, re, socket, html, time, os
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


async def read_page(url, include_links=False):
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
                links=[]
                if include_links and mime != 'text/plain':
                    from lxml import html as dom
                    tree=dom.fromstring(text)
                    for node in tree.xpath('//a[@href]'):
                        target_url=urljoin(url,node.get('href'))
                        parsed=urlsplit(target_url)
                        if parsed.scheme in ('http','https') and parsed.hostname==urlsplit(url).hostname:
                            label=' '.join(node.text_content().split())[:120]
                            if label and target_url not in [x['url'] for x in links]:links.append(dict(url=target_url,label=label))
                        if len(links)>=80:break
                if mime != "text/plain":
                    text = await asyncio.to_thread(
                        trafilatura.extract,
                        text,
                        include_comments=False,
                        include_tables=True,
                    )
                if not text:
                    raise ValueError("No readable page text")
                return dict(text=text[:100000],url=url,links=links) if include_links else text[:100000]
        raise ValueError("Too many redirects")


def passages(text, query):
    """Rank coherent paragraphs with surrounding labels rather than byte chunks."""
    from ..evidence import deduplicate
    text = deduplicate(text)
    wanted = terms(query)
    blocks = [b.strip() for b in re.split(r"\n\s*\n|(?<=[.!?])\s+(?=[A-Z])", text) if b.strip()]
    if len(blocks) == 1:
        lines = [b.strip() for b in text.splitlines() if b.strip()]
        blocks = []
        pending = []
        for line in lines:
            # Preserve complete contiguous table rows with their labels.
            if line.startswith('|'):
                pending.append(line)
                continue
            if pending and pending[-1].startswith('|'):
                blocks.append("\n".join(pending)); pending = []
            if len(line) < 100 and not re.search(r'[.!?]$', line):
                pending.append(line)
            else:
                blocks.append("\n".join(pending + [line])); pending = []
        if pending: blocks.append("\n".join(pending))
    ranked = sorted(range(len(blocks)), key=lambda i: (len(wanted & terms(blocks[i])), -len(blocks[i])), reverse=True)
    selected = set()
    used = 0
    for i in ranked:
        if not wanted & terms(blocks[i]): continue
        # Keep the preceding heading/labels with the fact when short.
        indices = ([i-1] if i and len(blocks[i-1]) < 100 else []) + [i]
        for j in indices:
            if j not in selected and used + len(blocks[j]) <= 6000:
                selected.add(j); used += len(blocks[j])
        if used >= 4000: break
    return "\n\n".join(blocks[i] for i in sorted(selected))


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
        domain_terms = terms(u.hostname.replace(".", " "))
        compact_query = "".join(sorted(wanted))
        entity_match = any(len(t) >= 5 and (t in compact_query or any(w in t for w in wanted if len(w)>=5)) for t in domain_terms)
        official = u.hostname.endswith((".gov", ".edu")) or ".gov." in u.hostname
        # Relevance dominates authority; this is ranking, not factual verification.
        score = (
            title_hits * 4
            + body_hits * 2
            + (5 if (official or entity_match) and overlap else 0)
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
        self.engine = os.environ.get('IM_SEARCH_ENGINE','brave')
        self.design = os.environ.get('IM_SEARCH_DESIGN','legacy')
        if self.design not in ('legacy','web','source'):raise ValueError('Unknown search design')
        self.provider = os.environ.get('IM_SEARCH_PROVIDER', 'searxng')
        if self.provider not in ('searxng', 'brave', 'tavily', 'parallel', 'parallel-api'):
            raise ValueError('IM_SEARCH_PROVIDER must be searxng, brave, tavily, parallel or parallel-api')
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
        if self.provider in ('parallel','parallel-api'):
            from .parallel import discover
            return await discover(self,query)
        if self.provider=='tavily':
            from .tavily import discover
            return await discover(self,query)
        if self.design != 'legacy':
            from .retrieval_v2 import discover
            async with asyncio.timeout(6):
                return await discover(self,query)
        key = " ".join(query.lower().split())
        cached = self.cached(self.cache, key)
        if cached is not None:
            return [dict(s) for s in cached]
        if self.provider == 'brave':
            return await self.brave_discover(query)
        async with asyncio.timeout(6):
            if self.engine != 'auto':
                from .retrieval_v2 import request
                self.trace=dict(version=1,design='legacy',query=query,requests=[],fetches=[])
                raw=await request(self,query,self.engine)
                relaxed=unquoted_question(query)
                if not raw and relaxed!=query:raw=await request(self,relaxed,self.engine)
            else:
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
                    # Whole-question quotes often originate as a spoken/UI wrapper.
                    # Preserve intentional phrase searches; relax only a quoted
                    # question after an empty result, within the same deadline.
                    relaxed = unquoted_question(query)
                    if not raw and relaxed != query:
                        r = await c.get('/search', params={'q':relaxed, 'format':'json',
                            'categories':'general', 'language':'en-US'})
                        r.raise_for_status()
                        payload = r.json()
                        raw = payload.get('results', [])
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
            if hosts.get(host, 0) >= (4 if 'site:reddit.com' in query.lower() else 2):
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

    async def brave_discover(self, query):
        # Only the public query is transmitted: no chat, personality or user IDs.
        # The provider still sees the account token and network IP.
        key = os.environ.get('BRAVE_SEARCH_API_KEY')
        if not key:
            raise ValueError('Brave requires BRAVE_SEARCH_API_KEY configured locally.')
        async with httpx.AsyncClient(trust_env=False, timeout=4) as client:
            response = await client.get('https://api.search.brave.com/res/v1/web/search',
                headers={'X-Subscription-Token':key, 'Accept':'application/json'},
                params={'q':query, 'count':10, 'search_lang':'en', 'country':'US'})
            # Do not expose request headers or token in application errors.
            if response.status_code != 200:
                raise ValueError('Brave search request failed (HTTP %s).' % response.status_code)
            raw = response.json().get('web', {}).get('results', [])
        candidates = rank_results([dict(url=r.get('url'), title=r.get('title'),
            content=r.get('description','')) for r in raw], query)
        result=[]
        for source in candidates:
            try:
                async with asyncio.timeout(1.2): await public_target(source['url'])
            except (OSError, ValueError, TimeoutError): continue
            result.append(source | {'number':len(result)+1})
            if len(result)==4: break
        if not result: raise ValueError('Brave returned no relevant public results.')
        return result

    async def enrich(self, sources, query):
        if self.provider in ('tavily','parallel','parallel-api'):
            from ..retrieval_evidence import select
            return select(sources,query)
        if self.design != 'legacy':
            from .retrieval_v2 import enrich
            return await enrich(self,sources,query)
        async def one(s):
            try:
                async with asyncio.timeout(3.5):
                    text = self.cached(self.pages, s["url"])
                    if text is None:
                        text = await read_page(s["url"])
                        self.remember(self.pages, s["url"], text, 12)
                    # Remove common non-content blocks before passage selection.
                    text = re.split(r"(?i)help us improve|report an issue|your email|leave a reply", text)[0]
                    if not (terms(text) & terms(query)):
                        return s
                    placeholders=set(re.findall(r'\b(?:Restaurant|Store|Company|Business|Hotel) [A-Z]\b',text))
                    if len(placeholders)>=3 and re.search(r'\b(?:best|recommend\w*|top|suggest\w*)\b',query,re.I):
                        return s | {'page_error':'TemplatePlaceholderContent', 'quality_flags':['repeated placeholder names']}
                    from ..retrieval_evidence import clean_markdown
                    s = s | {"excerpt": text, "selection_text":clean_markdown(text), "snippet_only": False}
            except Exception as exc:
                s = s | {'page_error': type(exc).__name__}
                if isinstance(exc, httpx.HTTPStatusError): s['page_status'] = exc.response.status_code
            return s

        documents = await asyncio.gather(*(one(s) for s in sources))
        from ..retrieval_evidence import select
        # Rank once across full documents; preserve labels and don't re-rank the packet later.
        return select(documents,query,budget=420)


def unquoted_question(query):
    value = query.strip()
    if len(value)>2 and (value[0],value[-1]) in [('"','"'), ('“','”')]:
        inner=value[1:-1].strip()
        if re.match(r'(?i)^(?:why|how|what|when|where|who|which|is|are|does|do|can)\b',inner) and inner.endswith('?'):
            return inner
    return query
