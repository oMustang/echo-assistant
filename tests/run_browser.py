"""Isolated browser acceptance harness. Requires node + playwright + installed Chromium."""

import os, subprocess, sys, tempfile, time, urllib.request
from pathlib import Path

root = Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory(prefix="im-ui-") as data:
    env = os.environ | {
        "IM_DATA_DIR": data,
        "PYTHONPATH": str(root / "backend") + os.pathsep + str(root / "tests"),
    }
    log = open(Path(data) / "server.log", "w")
    server = subprocess.Popen(
        [sys.executable, str(root / "tests/ui_server.py")],
        env=env,
        stdout=log,
        stderr=log,
    )
    try:
        for _ in range(40):
            try:
                urllib.request.urlopen(
                    "http://127.0.0.1:8765/api/settings", timeout=1
                ).close()
                break
            except Exception:
                time.sleep(0.2)
        else:
            raise RuntimeError("Browser fixture server did not start")
        result = subprocess.run(["node", str(root / "tests/browser.cjs")], env=env)
        if result.returncode:
            log.flush()
            print((Path(data) / "server.log").read_text())
        sys.exit(result.returncode)
    finally:
        server.terminate()
        try:
            server.wait(timeout=5)
        except subprocess.TimeoutExpired:
            server.kill()
            server.wait()
        log.close()
