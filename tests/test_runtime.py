import json
from pathlib import Path
import pytest
from im import runtime


@pytest.fixture
def artifact(tmp_path, monkeypatch):
    model = tmp_path / runtime.FILENAME
    model.write_bytes(b"test-only GGUF fixture")
    binary = tmp_path / "llama-server"
    binary.write_text("test-only executable fixture")
    binary.chmod(0o700)
    manifest = dict(repository=runtime.REPOSITORY, filename=runtime.FILENAME,
                    context=4096, model_path=str(model), runtime_path=str(binary),
                    bytes=model.stat().st_size, sha256=runtime.digest(model),
                    runtime_sha256=runtime.digest(binary))
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps(manifest))
    monkeypatch.setattr(runtime, "manifest_path", lambda: path)
    return manifest, model, binary, path


def test_exact_model_and_runtime_integrity(artifact):
    manifest, model, binary, _ = artifact
    assert runtime.load_manifest() == manifest
    model.write_bytes(b"corrupt")
    with pytest.raises(RuntimeError, match="size/SHA-256"):
        runtime.load_manifest()


def test_runtime_binary_replacement_rejected(artifact):
    _, _, binary, _ = artifact
    binary.write_bytes(b"different executable")
    with pytest.raises(RuntimeError, match="executable SHA-256"):
        runtime.load_manifest()


def test_other_model_cannot_be_silently_substituted(artifact):
    manifest, _, _, path = artifact
    manifest["repository"] = "other/model"
    path.write_text(json.dumps(manifest))
    with pytest.raises(RuntimeError, match="user-selected recovered"):
        runtime.load_manifest()


def test_context_and_cache_are_bounded(artifact):
    args = runtime.command(artifact[0])
    for key, value in [("--ctx-size", "4096"), ("--cache-ram", "512"),
                       ("--host", "127.0.0.1"), ("--port", "8081"),
                       ("--parallel", "1"), ("--n-gpu-layers", "all")]:
        assert args[args.index(key)+1] == value
    assert "--no-mmproj" in args and "--draft" not in args
    assert args[args.index('--log-verbosity')+1] == '4'
    assert args[args.index('--reasoning')+1] == 'off'
    assert '--no-reasoning-preserve' in args


def test_close_never_signals_unrelated_pids(tmp_path, monkeypatch):
    monkeypatch.setattr(runtime, "data_dir", lambda: tmp_path)
    record = tmp_path / "llamacpp-process.json"
    record.write_text('{"pid":9999}')
    events = []
    class Child:
        pid = 123
        def poll(self): return None
        def terminate(self): events.append("terminate-own-child")
        def wait(self, timeout): events.append("reap-own-child")
    managed = runtime.ManagedRuntime()
    managed.process = Child()
    managed.close()
    assert events == ["terminate-own-child", "reap-own-child"]
    assert record.exists()


def test_no_child_means_no_process_is_stopped():
    runtime.ManagedRuntime().close()


@pytest.mark.parametrize('gpu', [True, False])
def test_start_requires_real_metal_placement_in_current_logs(artifact, monkeypatch, tmp_path, gpu):
    manifest, _, _, path = artifact
    monkeypatch.setattr(runtime, 'data_dir', lambda: tmp_path)
    monkeypatch.setattr(runtime, 'preflight', lambda value: runtime.command(value))
    stopped = []
    class Child:
        pid = 123
        def __init__(self, args, stdout, stderr):
            stdout.write('ggml_metal_init: found device: Apple M1 Max\nload_tensors: offloaded 65/65 layers to GPU\nMTL0_Mapped model buffer size = 10827 MiB\n' if gpu else 'CPU backend\n')
        def poll(self): return None
        def terminate(self): stopped.append(True)
        def wait(self, timeout): return 0
    class Response:
        status_code = 200
        def raise_for_status(self): pass
        def json(self): return {'chat_template': 'native template', 'default_generation_settings': {'n_ctx':4096}}
    class Client:
        def __init__(self, **kwargs): pass
        def __enter__(self): return self
        def __exit__(self, *args): pass
        def get(self, url): return Response()
    monkeypatch.setattr(runtime.subprocess, 'Popen', Child)
    monkeypatch.setattr(runtime.httpx, 'Client', Client)
    managed = runtime.ManagedRuntime()
    if gpu:
        managed.start()
        assert json.loads(path.read_text())['native_template_sha256']
        managed.close()
    else:
        with pytest.raises(RuntimeError, match='Metal and full GPU'):
            managed.start()
    assert stopped and not (tmp_path/'llamacpp-process.json').exists()


def test_reddit_batch_profile_and_context_expansion(artifact):
    from im.profiles import PRESETS, Profile
    manifest = dict(artifact[0], profile=PRESETS['q8-4096-b256'].values())
    args = runtime.command(manifest)
    assert args[args.index('--batch-size')+1] == '256'
    assert args[args.index('--load-mode')+1] == 'mmap'
    manifest['profile'] = PRESETS['q8-65536'].values()
    args = runtime.command(manifest)
    assert args[args.index('--ctx-size')+1] == '65536'
    assert PRESETS['q8-65536'].sha256() != PRESETS['q8-4096'].sha256()
    with pytest.raises(ValueError):
        Profile(batch=128, microbatch=256)
    with pytest.raises(ValueError):
        Profile(cache_ram_mib=-1)


def test_stale_records_removed_only_after_all_pids_verified(tmp_path, monkeypatch):
    import os
    (tmp_path/'server.pid').write_text('123')
    (tmp_path/'llamacpp-process.json').write_text(json.dumps({'pid':456}))
    def absent(pid, sig):
        assert sig == 0
        raise ProcessLookupError()
    monkeypatch.setattr(os,'kill',absent)
    assert runtime.clear_stale_test_records(tmp_path)==2
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize('denied',[False,True])
def test_live_or_unverifiable_record_preserves_all_records(tmp_path, monkeypatch, denied):
    import os
    (tmp_path/'server.pid').write_text('123')
    (tmp_path/'llamacpp-process.json').write_text(json.dumps({'pid':456}))
    def probe(pid, sig):
        assert sig == 0
        if pid==123: raise ProcessLookupError()
        if denied: raise PermissionError()
    monkeypatch.setattr(os,'kill',probe)
    with pytest.raises(RuntimeError):runtime.clear_stale_test_records(tmp_path)
    assert len(list(tmp_path.iterdir()))==2
