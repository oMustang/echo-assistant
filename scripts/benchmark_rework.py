"""Run the initial latency/cache diagnostic and forty-case answer review."""
import argparse
from pathlib import Path
import subprocess
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runtime", required=True, choices=["ollama", "llamacpp"])
    parser.add_argument("--runs", type=int, default=30)
    parser.add_argument("--turns", type=int, default=100)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    if min(args.runs, args.turns) < 1:
        parser.error("counts must be positive")
    root = Path(__file__).resolve().parents[1]
    subprocess.run([sys.executable, str(root / "scripts/benchmark_latency.py"),
                    "--runtime", args.runtime, "--runs", str(args.runs), "--turns", str(args.turns),
                    "--seed", str(args.seed)], cwd=root, check=True)
    subprocess.run([sys.executable, str(root / "scripts/benchmark_quality.py"),
                    "--runtime", args.runtime, "--seed", str(args.seed)], cwd=root, check=True)


if __name__ == "__main__":
    main()
