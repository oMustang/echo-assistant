"""Prepare and launch an isolated native Echo test session."""
import argparse
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import httpx
from im.config import data_dir, OLLAMA
from im.db import DB
from im.profiles import PRESETS
from im.runtime import manifest_path, load_manifest, clear_stale_test_records

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--profile', choices=PRESETS, default='q8-4096')
    parser.add_argument('--prepare', action='store_true', help='Install missing CMake and prepare verified model/runtime artifacts')
    parser.add_argument('--skip-baseline', action='store_true', help='Explicitly skip the initial old-runtime smoke baseline; acceptance still requires comparison')
    parser.add_argument('--search-provider',choices=['searxng','tavily','parallel','parallel-api'],help='Explicit provider for this test launch; printed below and never a paid fallback')
    args = parser.parse_args()
    production = data_dir()
    subprocess.run([str(ROOT/'scripts/backup')], cwd=ROOT, check=True)
    if args.prepare:
        if not shutil.which('cmake'):
            subprocess.run(['brew', 'install', 'cmake'], check=True)
        if not manifest_path().exists():
            subprocess.run([str(ROOT/'scripts/prepare-llama')], cwd=ROOT, check=True)
    artifact = load_manifest()
    profile = PRESETS[args.profile]
    # Verify allocation ownership before changing test settings or starting a child.
    try:
        removed = clear_stale_test_records(production/'testing')
    except RuntimeError as exc:
        raise SystemExit(str(exc)) from None
    if removed:
        print(f'Removed {removed} stale test-session PID records.', flush=True)
    marker = production/'testing-baseline.json'
    if not marker.exists() and not args.skip_baseline:
        print('Capturing initial old-runtime smoke baseline (not full acceptance).', flush=True)
        subprocess.run([str(ROOT/'scripts/benchmark-rework'), '--runtime', 'ollama', '--runs', '3', '--turns', '10'], cwd=ROOT, check=True)
        marker.write_text(json.dumps({'baseline':'initial smoke captured; review benchmark failure counts; full acceptance pending'}))
    # Do not allow duplicate residency or signal a service whose ownership is unknown.
    with httpx.Client(trust_env=False, timeout=3) as client:
        try:
            response = client.get(OLLAMA+'/api/ps')
        except httpx.ConnectError:
            response = None
        if response is not None:
            raise SystemExit('Ollama is still reachable. Quit its application/service, then rerun this command. No process was killed.')
    isolated = production/'testing'
    isolated.mkdir(exist_ok=True, mode=0o700)
    source = production/'im.sqlite3'
    if not (isolated/'im.sqlite3').exists() and source.exists():
        with sqlite3.connect(source.as_uri()+'?mode=ro', uri=True) as src, sqlite3.connect(isolated/'im.sqlite3') as dst:
            src.backup(dst)
    db = DB(isolated)
    if not db.prompt():
        raise SystemExit('Save your authoritative Echo personality in the existing app before testing.')
    db.save_settings({'runtime':'llamacpp', 'model':'echo', 'num_ctx':profile.context,
                      'max_tokens':profile.output, 'search_context_policy':'compact'})
    artifact.update(profile=profile.values(), profile_sha256=profile.sha256(),
                    context=profile.context, output=profile.output)
    serialized = json.dumps(artifact, indent=2)+'\n'
    (isolated/'llamacpp-manifest.json').write_text(serialized)
    (isolated/'llamacpp-manifest.json').chmod(0o600)
    history = isolated/'profiles'
    history.mkdir(exist_ok=True, mode=0o700)
    snapshot = history/(profile.sha256()+'.json')
    if not snapshot.exists():
        snapshot.write_text(serialized)
        snapshot.chmod(0o600)
    prepared = production/'audio-prepared.json'
    if prepared.exists():
        shutil.copy2(prepared, isolated/'audio-prepared.json')
    env = os.environ.copy()
    env['IM_DATA_DIR'] = str(isolated)
    if args.search_provider:env['IM_SEARCH_PROVIDER']=args.search_provider
    print('Search provider: '+env.get('IM_SEARCH_PROVIDER','searxng')+' (this launch only)',flush=True)
    print(f'Test profile: {args.profile}\nTest chats: {isolated}\nProduction selection unchanged. Ctrl+C stops this test app and its native child.', flush=True)
    subprocess.run([str(ROOT/'scripts/start')], cwd=ROOT, env=env, check=True)


if __name__ == '__main__':
    try:
        main()
    except (httpx.HTTPError, subprocess.CalledProcessError, RuntimeError) as exc:
        raise SystemExit(f'Test setup stopped: {exc}') from exc
