import os, signal, subprocess
from im.config import data_dir

p = data_dir() / "server.pid"
if not p.exists():
    raise SystemExit("IM is not running (no managed server PID).")
pid = int(p.read_text())
try:
    command = subprocess.check_output(
        ["ps", "-p", str(pid), "-o", "command="], text=True
    ).strip()
    if "scripts/launch.py" not in command:
        raise SystemExit("PID no longer belongs to IM; no process was stopped.")
    os.kill(pid, signal.SIGINT)
    print(
        "Stopping IM. Ollama and search are left running. Stop search with ./scripts/search-stop."
    )
except (ProcessLookupError, subprocess.CalledProcessError):
    p.unlink(missing_ok=True)
    print("IM was already stopped.")
