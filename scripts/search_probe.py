"""A bounded service-readiness and actual JSON search check."""

import sys, time
import httpx


def probe(client, sleep=time.sleep, clock=time.monotonic):
    deadline = clock() + 35
    last = "Search has not become ready."
    while clock() < deadline:
        try:
            ready = client.get("/config", timeout=2)
            ready.raise_for_status()
            r = client.get(
                "/search",
                params={"q": "Seattle public golf courses", "format": "json"},
                timeout=7,
            )
            if r.status_code in (502, 503, 504):
                last = "Search service is still starting."
                sleep(0.75)
                continue
            r.raise_for_status()
            results = r.json().get("results", [])
            if not results:
                raise ValueError(
                    "Search is reachable but returned no results. Check engine rate limits with docker compose logs."
                )
            print("Search JSON verified:", len(results), "results")
            return
        except (httpx.TransportError,) as e:
            last = str(e)
            sleep(0.75)
        except httpx.HTTPStatusError as e:
            if e.response.status_code not in (502, 503, 504):
                raise
            last = str(e)
            sleep(0.75)
    raise ValueError(
        "Search did not become ready in 35 seconds: "
        + last
        + ". IM can still start; inspect docker compose logs --tail=80 searxng."
    )


if __name__ == "__main__":
    try:
        with httpx.Client(base_url="http://127.0.0.1:8888", trust_env=False) as c:
            probe(c)
    except Exception as e:
        sys.exit("Search JSON check: " + str(e))
