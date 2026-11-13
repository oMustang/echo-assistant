"""Verified native runtime configuration and ownership of one child process."""
import hashlib
import json
import os
import re
import socket
import subprocess
import time
from pathlib import Path
import httpx
from .config import data_dir, LLAMACPP
from .profiles import from_manifest

REPOSITORY = "Joakimpalm-Zen/Qwen3.8-27B-GSQ-RCO-IQ3_S-recovered-GGUF"
FILENAME = "Qwen3.8-27B-GSQ-RCO-IQ3_S-recovered.gguf"


def digest(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def manifest_path():
    return data_dir() / "llamacpp-manifest.json"


def load_manifest(verify=True):
    path = manifest_path()
    if not path.exists():
        raise RuntimeError("llama.cpp is not prepared. Run ./scripts/prepare-llama first.")
    value = json.loads(path.read_text())
    if value.get("repository") != REPOSITORY or value.get("filename") != FILENAME:
        raise RuntimeError("Manifest does not identify the user-selected recovered model")
    from_manifest(value)
    model = Path(value["model_path"])
    binary = Path(value["runtime_path"])
    if not model.is_file() or not binary.is_file() or not os.access(binary, os.X_OK):
        raise RuntimeError("Manifest model or runtime executable is missing")
    if verify:
        if model.stat().st_size != value["bytes"] or digest(model) != value["sha256"]:
            raise RuntimeError("Model size/SHA-256 mismatch; refusing to load it")
        if digest(binary) != value["runtime_sha256"]:
            raise RuntimeError("Runtime executable SHA-256 mismatch")
    return value


def command(manifest):
    profile = from_manifest(manifest)
    return [manifest["runtime_path"], "-m", manifest["model_path"],
            "--host", "127.0.0.1", "--port", "8081", "--alias", "echo",
            "--ctx-size", str(profile.context), "--parallel", "1", "--n-gpu-layers", "all",
            "--flash-attn", "on", "--cache-type-k", profile.kv_k,
            "--cache-type-v", profile.kv_v,
            "--batch-size", str(profile.batch), "--ubatch-size", str(profile.microbatch),
            "--cache-ram", str(profile.cache_ram_mib), "--load-mode", profile.load_mode,
            "--sleep-idle-seconds", str(profile.sleep_idle_seconds),
            "--no-mmproj", "--jinja", "--reasoning", "off", "--no-reasoning-preserve",
            "--chat-template-file", str(Path(__file__).resolve().parents[2] / 'assets' / 'chat-template.jinja'),
            # Pinned build maps core GGML INFO (placement/allocation) to level 4.
            "--log-verbosity", "4",
            "--metrics"]


def preflight(manifest):
    args = command(manifest)
    result = subprocess.run([args[0], "--help"], text=True, capture_output=True, check=True)
    help_text = result.stdout + result.stderr
    missing = [arg for arg in args[1:] if arg.startswith("--") and arg not in help_text]
    if missing:
        raise RuntimeError(f"Pinned runtime lacks required flags: {missing}")
    with socket.socket() as sock:
        try:
            sock.bind(("127.0.0.1", 8081))
        except OSError as exc:
            raise RuntimeError("Cannot bind inference port 8081. Inspect its listener; no process was stopped.") from exc
    return args


class ManagedRuntime:
    """Only stops its own unreaped Popen child, never a PID found on a port."""
    def __init__(self):
        self.process = None
        self.log = None

    def start(self, deadline=180):
        manifest = load_manifest()
        args = preflight(manifest)
        root = data_dir()
        self.log = (root / "llamacpp.log").open("a", buffering=1)
        log_offset = (root / "llamacpp.log").stat().st_size
        os.chmod(root / "llamacpp.log", 0o600)
        try:
            self.process = subprocess.Popen(args, stdout=self.log, stderr=subprocess.STDOUT)
            (root / "llamacpp-process.json").write_text(json.dumps({
                "pid": self.process.pid, "parent_pid": os.getpid(), "command": args,
                "runtime_sha256": manifest["runtime_sha256"], "started_unix": time.time()}))
            tick = time.monotonic()
            with httpx.Client(trust_env=False, timeout=2) as client:
                while time.monotonic() - tick < deadline:
                    if self.process.poll() is not None:
                        raise RuntimeError("llama.cpp exited during load. Inspect llamacpp.log.")
                    try:
                        response = client.get(LLAMACPP + "/health")
                        if response.status_code == 200:
                            props = client.get(LLAMACPP + "/props")
                            props.raise_for_status()
                            served = props.json().get('default_generation_settings', {}).get('n_ctx')
                            if served != from_manifest(manifest).context:
                                raise RuntimeError('Served context does not match selected allocation profile')
                            template = props.json().get("chat_template", "")
                            if not template:
                                raise RuntimeError("Runtime did not expose its native chat template")
                            with (root / "llamacpp.log").open() as stream:
                                stream.seek(log_offset)
                                startup = stream.read()
                            placement = re.findall(r"offloaded\s+(\d+)/(\d+)\s+layers to GPU", startup)
                            metal_device = re.search(
                                r"ggml_metal_init:.*(?:found|picking).*device|Metal device|MTL\d+.*(?:model|KV) buffer size",
                                startup, re.I)
                            if not metal_device or not placement or any(int(a) != int(b) or int(a) == 0 for a, b in placement):
                                raise RuntimeError("Logs did not confirm Metal and full GPU layer placement; refusing silent fallback")
                            manifest["native_template_sha256"] = hashlib.sha256(template.encode()).hexdigest()
                            manifest["placement_evidence"] = [line for line in startup.splitlines()
                                if re.search(r"offloaded|(?:metal|MTL\d+).*buffer size|metal.*device", line, re.I)]
                            manifest["launch_command"] = args
                            manifest_path().write_text(json.dumps(manifest, indent=2) + "\n")
                            return
                    except httpx.TransportError:
                        pass
                    time.sleep(.25)
            raise RuntimeError("llama.cpp health deadline exceeded. Inspect llamacpp.log.")
        except BaseException:
            self.close()
            raise

    def close(self):
        if self.process is not None:
            if self.process.poll() is None:
                self.process.terminate()
                try:
                    self.process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    self.process.kill()
                    self.process.wait(timeout=5)
            record = data_dir() / "llamacpp-process.json"
            if record.exists() and json.loads(record.read_text()).get("pid") == self.process.pid:
                record.unlink()
            self.process = None
        if self.log:
            self.log.close()
            self.log = None


def clear_stale_test_records(root):
    """Remove only records whose PID is confirmed absent; never signal a process."""
    import os
    candidates = []
    for name in ('server.pid', 'llamacpp-process.json'):
        path = root / name
        if not path.exists():
            continue
        raw = path.read_text()
        try:
            pid = int(json.loads(raw)['pid']) if name.endswith('.json') else int(raw.strip())
            if pid <= 0:
                raise ValueError()
        except (ValueError, TypeError, KeyError):
            raise RuntimeError(f'Invalid test PID record: {path}. No records were removed.') from None
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            candidates.append((path, raw))
        except PermissionError:
            raise RuntimeError(f'Cannot verify test PID {pid}; no records were removed.') from None
        else:
            raise RuntimeError(f'Test PID {pid} is still active. Stop the earlier test session before restarting.')
    # Validate every record before removing any, and avoid removing a replacement.
    for path, raw in candidates:
        if path.read_text() != raw:
            raise RuntimeError('Test PID record changed during verification; retry.')
    for path, _ in candidates:
        path.unlink()
    return len(candidates)
