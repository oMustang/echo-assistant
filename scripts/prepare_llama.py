"""Pin, download and verify the selected GGUF; build native Metal llama.cpp.

This prepares artifacts only. It does not start inference or modify live settings.
"""
import argparse
import json
import platform
import re
import shutil
import subprocess
import time
from pathlib import Path
from urllib.parse import quote
import httpx
from im.config import data_dir
from im.runtime import REPOSITORY, FILENAME, digest, manifest_path

ROOT = Path(__file__).resolve().parents[1]


def metadata(client, revision):
    response = client.get(f"https://huggingface.co/api/models/{REPOSITORY}/revision/{quote(revision, safe='')}",
                          params={"blobs": "true"})
    response.raise_for_status()
    info = response.json()
    commit = info["sha"]
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise RuntimeError("Publisher did not provide a full repository revision")
    entry = next(s for s in info["siblings"] if s["rfilename"] == FILENAME)
    lfs = entry.get("lfs", {})
    sha = lfs.get("sha256")
    if not sha or not re.fullmatch(r"[0-9a-f]{64}", sha):
        raise RuntimeError("Publisher SHA-256 unavailable; refusing unverified download")
    return info, commit, lfs.get("size", entry.get("size")), sha


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model-revision", default="main")
    parser.add_argument("--runtime-commit", help="Full upstream commit; otherwise resolve and pin HEAD once")
    args = parser.parse_args()
    if platform.system() != "Darwin" or platform.machine() != "arm64":
        parser.error("This preparation recipe requires native Apple Silicon macOS")
    for tool in ("git", "cmake"):
        if not shutil.which(tool):
            parser.error(f"Missing {tool}; install it first (cmake: brew install cmake)")
    if manifest_path().exists():
        parser.error("A manifest already exists. Preserve it before preparing a different pinned build.")
    # Consistent source/database backup precedes all preparation changes.
    subprocess.run([str(ROOT / "scripts/backup")], cwd=ROOT, check=True)
    models = data_dir() / "models"
    models.mkdir(parents=True, exist_ok=True, mode=0o700)
    with httpx.Client(follow_redirects=True, trust_env=False, timeout=120) as client:
        info, revision, size, sha = metadata(client, args.model_revision)
        directory = models / revision
        directory.mkdir(exist_ok=True, mode=0o700)
        target = directory / FILENAME
        if not target.exists() or target.stat().st_size != size or digest(target) != sha:
            temporary = target.with_suffix(".gguf.partial")
            print(f"Downloading selected model: {REPOSITORY}@{revision}/{FILENAME} ({size} bytes)", flush=True)
            started = last_report = time.monotonic()
            downloaded = 0
            with client.stream("GET", f"https://huggingface.co/{REPOSITORY}/resolve/{revision}/{FILENAME}") as response:
                response.raise_for_status()
                with temporary.open("wb") as stream:
                    for block in response.iter_bytes(8 * 1024 * 1024):
                        stream.write(block)
                        downloaded += len(block)
                        now = time.monotonic()
                        if now - last_report >= 2 or downloaded == size:
                            rate = downloaded / max(now - started, .001)
                            eta = max(0, size - downloaded) / max(rate, 1)
                            print(f"Download {downloaded/size:.1%}: {downloaded/1e9:.2f}/{size/1e9:.2f} GB, {rate/1e6:.1f} MB/s, ~{eta/60:.1f} min remaining", flush=True)
                            last_report = now
            print("Download complete. Verifying SHA-256 (this may take a moment)...", flush=True)
            if temporary.stat().st_size != size or digest(temporary) != sha:
                raise RuntimeError("Downloaded file failed size/SHA-256 verification")
            temporary.replace(target)
        target.chmod(0o600)
        recovery = next((s["rfilename"] for s in info["siblings"] if s["rfilename"].upper() == "RECOVERY.JSON"), None)
        if recovery:
            response = client.get(f"https://huggingface.co/{REPOSITORY}/resolve/{revision}/{recovery}")
            response.raise_for_status()
            (directory / "RECOVERY.json").write_text(response.text)
        (directory / "publisher-metadata.json").write_text(json.dumps(info, indent=2))
    runtime_commit = args.runtime_commit
    upstream = "https://github.com/ggml-org/llama.cpp.git"
    if not runtime_commit:
        runtime_commit = subprocess.check_output(["git", "ls-remote", upstream, "HEAD"], text=True).split()[0]
    if not re.fullmatch(r"[0-9a-f]{40}", runtime_commit):
        parser.error("Runtime commit must be a full 40-character commit hash")
    source = ROOT / ".tools" / f"llama.cpp-{runtime_commit}"
    if not source.exists():
        source.mkdir(parents=True)
        subprocess.run(["git", "init", str(source)], check=True)
        subprocess.run(["git", "-C", str(source), "fetch", "--depth", "1", upstream, runtime_commit], check=True)
        subprocess.run(["git", "-C", str(source), "checkout", "--detach", "FETCH_HEAD"], check=True)
    actual = subprocess.check_output(["git", "-C", str(source), "rev-parse", "HEAD"], text=True).strip()
    if actual != runtime_commit or subprocess.check_output(["git", "-C", str(source), "status", "--porcelain"], text=True).strip():
        raise RuntimeError("Runtime source revision differs or contains local edits")
    build = source / "build"
    subprocess.run(["cmake", "-S", str(source), "-B", str(build), "-DCMAKE_BUILD_TYPE=Release",
                    "-DGGML_METAL=ON", "-DGGML_METAL_EMBED_LIBRARY=ON", "-DGGML_NATIVE=ON"], check=True)
    subprocess.run(["cmake", "--build", str(build), "--config", "Release", "-j", "6",
                    "--target", "llama-server", "llama-bench"], check=True)
    binary = build / "bin" / "llama-server"
    version = subprocess.check_output([str(binary), "--version"], stderr=subprocess.STDOUT, text=True)
    manifest = {"repository": REPOSITORY, "revision": revision, "filename": FILENAME,
                "model_path": str(target), "bytes": size, "sha256": sha,
                "license": info.get("cardData", {}).get("license"),
                "runtime_commit": runtime_commit, "runtime_path": str(binary),
                "runtime_sha256": digest(binary), "runtime_version": version,
                "native_template_sha256": None, "context": 4096, "output": 512,
                "kv_k": "q8_0", "kv_v": "q8_0", "cache_ram_mib": 512,
                "acceptance": "pending: native load, Metal allocation, quality, latency and voice gates"}
    from im.runtime import command
    manifest["launch_command"] = command(manifest)
    path = manifest_path()
    path.write_text(json.dumps(manifest, indent=2) + "\n")
    path.chmod(0o600)
    print(f"Verified artifacts: {path}\nProduction settings unchanged. Capture baseline before unloading Ollama.")


if __name__ == "__main__":
    main()
