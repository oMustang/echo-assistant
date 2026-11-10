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
    for label, path, payload in (
        ("version", "/api/version", None),
        ("loaded_models", "/api/ps", None),
        ("model_info", "/api/show", {"model": model}),
    ):
        try:
            value, seconds = request("http://127.0.0.1:11434" + path, payload)
            if label == "model_info":
                value = {k: value.get(k) for k in ("details", "capabilities")}
            report[label] = value
            report[label + "_request_seconds"] = seconds
        except Exception as e:
            report[label + "_error"] = str(e)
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
