"""Finish the staged Mac diagnosis after the active controlled run exits."""
import subprocess, sys, time
from pathlib import Path
out = Path(sys.argv[1])
# No generation concurrency: wait for the first run's completion artifact.
while not (out/'summary.json').exists():
    time.sleep(2)
python = str(Path.cwd()/'.venv/bin/python')
subprocess.run([python,'scripts/benchmark_report.py',str(out)],check=True)
subprocess.run([python,'scripts/benchmark_lifecycle.py',str(out)],check=True)
subprocess.run(['scripts/benchmark-latency','--normal-sampling','--runs','5','--turns','12'],check=True)
