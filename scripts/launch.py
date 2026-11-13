import fcntl, json, os, signal, socket, subprocess, sys, threading, time, webbrowser
from pathlib import Path
import uvicorn
from im.config import data_dir
from im.app import create_app
from im.db import DB
from im.runtime import ManagedRuntime, load_manifest
from im.profiles import from_manifest


def main():
    root = data_dir()
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    lock = (root / "server.lock").open("a+")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        sys.exit("IM is already running. Open http://127.0.0.1:8765")
    with socket.socket() as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind(("127.0.0.1", 8765))
        except OSError:
            sys.exit(
                "Port 8765 is already in use. Stop the existing app before starting IM."
            )
    runtime = ManagedRuntime()
    if DB(root).settings()["runtime"] == "llamacpp":
        try:
            profile = from_manifest(load_manifest(verify=False))
            if DB(root).settings()['num_ctx'] != profile.context:
                raise RuntimeError('Saved context differs from selected runtime profile; select matching settings before startup')
            runtime.start()
        except Exception as exc:
            lock.close()
            sys.exit(str(exc))
    print(
        "IM → http://127.0.0.1:8765\nCtrl+C to stop. Health: ./scripts/doctor",
        flush=True,
    )
    pid = root / "server.pid"
    pid.write_text(str(os.getpid()))

    def open_when_ready():
        import urllib.request

        for _ in range(40):
            time.sleep(0.25)
            try:
                urllib.request.urlopen(
                    "http://127.0.0.1:8765/api/settings", timeout=1
                ).close()
                if os.environ.get("IM_NO_BROWSER") != "1":
                    webbrowser.open("http://127.0.0.1:8765")
                return
            except Exception:
                pass

    threading.Thread(target=open_when_ready, daemon=True).start()
    try:
        uvicorn.run(
            create_app(),
            host="127.0.0.1",
            port=8765,
            workers=1,
            log_level="info",
            timeout_graceful_shutdown=5,
        )
    finally:
        runtime.close()
        pid.unlink(missing_ok=True)
        lock.close()


if __name__ == "__main__":
    main()
