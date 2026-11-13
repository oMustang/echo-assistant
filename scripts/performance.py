#!/usr/bin/env python3
"""Read-only local diagnostic. Never prints prompts, chats, or search results."""

import json
import platform
import subprocess
import time
import urllib.request


def request(url, payload=None):
    tick = time.perf_counter()
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(
        url, data=data, headers={"Content-Type": "application/json"}
    )
    # Local services must not go through environment proxies.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(req, timeout=8) as response:
        value = json.load(response)
    return value, round(time.perf_counter() - tick, 3)


def main():
    report = {"platform": platform.platform()}
    model = "echo"
    try:
        settings, _ = request("http://127.0.0.1:8765/api/settings")
        model = settings.get("model", model)
        report["app"] = {
            k: settings.get(k)
            for k in ("model", "num_ctx", "max_tokens", "stt_model", "tts_model")
        }
    except Exception as e:
        report["app_error"] = str(e)
    import asyncio
    from im.providers.factory import provider
    from im.db import DB
    from im.config import data_dir
    settings = DB(data_dir()).settings()
    report['runtime'] = settings['runtime']
    try:
        info = asyncio.run(provider(settings).inspect(settings['model']))
        report['inference'] = {k: info.get(k) for k in ('runtime', 'model', 'details', 'capabilities', 'context', 'template_sha256')}
    except Exception as exc:
        report['inference_error'] = str(exc)
    if platform.system() == "Darwin":
        for label, args in (
            ("swap", ["/usr/sbin/sysctl", "vm.swapusage"]),
            ("memory", ["/usr/bin/memory_pressure", "-Q"]),
        ):
            try:
                result = subprocess.run(args, capture_output=True, text=True, timeout=5)
                report[label] = result.stdout.strip() or result.stderr.strip()
            except Exception as e:
                report[label + "_error"] = str(e)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
