import os, subprocess, sys, tempfile, time, urllib.request, json
from pathlib import Path

root = Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory(prefix="im-start-") as data:
    env = os.environ | {
        "IM_DATA_DIR": data,
        "IM_NO_BROWSER": "1",
        "PYTHONPATH": str(root / "backend"),
    }
    started = time.perf_counter()
    p = subprocess.Popen(
        [sys.executable, str(root / "scripts/launch.py")],
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    try:
        for _ in range(40):
            try:
                with urllib.request.urlopen(
                    "http://127.0.0.1:8765/api/settings", timeout=1
                ) as r:
                    settings = json.load(r)
                break
            except Exception:
                time.sleep(0.1)
        else:
            raise RuntimeError("Startup failed")
        ready = time.perf_counter() - started
        with urllib.request.urlopen("http://127.0.0.1:8765/", timeout=2) as r:
            assert '<div id="root">' in r.read().decode()
        duplicate = subprocess.run(
            [sys.executable, str(root / "scripts/launch.py")],
            env=env,
            capture_output=True,
            text=True,
            timeout=5,
        )
        assert (
            duplicate.returncode != 0
            and "already running" in duplicate.stderr + duplicate.stdout
        )
        assert settings["auto_speak"] is True
        with urllib.request.urlopen(
            "http://127.0.0.1:8765/api/health", timeout=12
        ) as r:
            health = json.load(r)
        print(
            json.dumps(
                {
                    "ready_seconds": round(ready, 3),
                    "built_frontend_served": True,
                    "duplicate_start_blocked": True,
                    "default_auto_speak": settings["auto_speak"],
                    "real_provider_health": health,
                },
                indent=2,
            )
        )
    finally:
        p.send_signal(__import__("signal").SIGINT)
        try:
            p.wait(timeout=10)
        except subprocess.TimeoutExpired:
            p.kill()
            p.wait()
        print(
            "Clean shutdown:",
            p.returncode == 0,
            "pid file removed:",
            not (Path(data) / "server.pid").exists(),
        )
