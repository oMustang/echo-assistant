import asyncio, json, platform, shutil, time, sqlite3
from importlib.metadata import version, PackageNotFoundError
import httpx
from im.config import OLLAMA, SEARCH, data_dir
from im.config import DEFAULTS


async def main():
    print("IM diagnostic —", platform.platform(), platform.machine())
    for package in ["fastapi", "httpx", "trafilatura", "mlx-audio", "misaki"]:
        try:
            print(package, version(package))
        except PackageNotFoundError:
            print(package, "not installed")
    print("ffmpeg:", shutil.which("ffmpeg") or "missing")
    print("Data:", data_dir())
    async with httpx.AsyncClient(trust_env=False, timeout=20) as c:
        selected = DEFAULTS["model"]
        path = data_dir() / "im.sqlite3"
        if path.exists():
            with sqlite3.connect(path.as_uri() + "?mode=ro", uri=True) as db:
                row = db.execute("SELECT value FROM settings WHERE key='model'").fetchone()
                if row:
                    selected = json.loads(row[0])
        for name, url, payload in [
            ("Ollama model", OLLAMA + "/api/show", {"model": selected}),
            ("Search JSON", SEARCH + "/search", None),
            ("App", "http://127.0.0.1:8765/api/health", None),
        ]:
            tick = time.perf_counter()
            try:
                r = (
                    await c.post(url, json=payload)
                    if payload
                    else await c.get(
                        url,
                        params=(
                            {"q": "Seattle public golf courses", "format": "json"}
                            if name == "Search JSON"
                            else None
                        ),
                    )
                )
                r.raise_for_status()
                result = r.json()
                if name == "Search JSON":
                    count = len(result.get("results", []))
                    print(
                        name,
                        ":",
                        count,
                        "results",
                        round(time.perf_counter() - tick, 2),
                        "s",
                    )
                    for s in result.get("results", [])[:3]:
                        print(" ", s.get("title"), s.get("url"))
                    if count == 0:
                        print(
                            " Search is reachable but returned no evidence; inspect engine failures."
                        )
                elif payload:
                    print(
                        name,
                        ": ready",
                        selected,
                        "saved prompt:",
                        bool(result.get("system")),
                        "capabilities:",
                        result.get("capabilities"),
                    )
                else:
                    print(name, ":", json.dumps(result, indent=2))
            except Exception as e:
                print(name, ": unavailable —", str(e))
    print(
        "For Mac memory measurements: memory_pressure; sysctl vm.swapusage; top -l 1 -stats pid,command,mem"
    )
    print(
        "Target-Mac voice validation: ./scripts/smoke-audio /path/to/your-recording.wav"
    )


asyncio.run(main())
