import asyncio, json, platform, shutil, time
from importlib.metadata import version, PackageNotFoundError
import httpx
from im.config import SEARCH, data_dir
from im.db import DB
from im.providers.factory import provider


async def main():
    print('Echo diagnostic —', platform.platform(), platform.machine())
    for package in ['fastapi', 'httpx', 'trafilatura', 'mlx-audio', 'misaki']:
        try:
            print(package, version(package))
        except PackageNotFoundError:
            print(package, 'not installed')
    print('ffmpeg:', shutil.which('ffmpeg') or 'missing')
    print('Data:', data_dir())
    settings = DB(data_dir()).settings()
    print('Selected runtime:', settings['runtime'], 'model:', settings['model'])
    try:
        info = await provider(settings).inspect(settings['model'])
        print('Inference:', json.dumps({k: info.get(k) for k in ('runtime', 'model', 'capabilities', 'context', 'template_sha256')}, indent=2))
        if settings['runtime'] == 'llamacpp':
            from im.runtime import load_manifest
            manifest = load_manifest(verify=False)
            print('Artifact:', manifest['repository'], '@', manifest['revision'])
            print('Runtime commit:', manifest['runtime_commit'])
            print('Acceptance:', manifest['acceptance'])
            if info['template_sha256'] != manifest['native_template_sha256']:
                print('ERROR: served template differs from pinned manifest')
    except Exception as exc:
        print('Inference unavailable:', str(exc))
    async with httpx.AsyncClient(trust_env=False, timeout=20) as client:
        for name, url, params in [
            ('Search JSON', SEARCH + '/search', {'q': 'Seattle public golf courses', 'format': 'json'}),
            ('App', 'http://127.0.0.1:8765/api/health', None),
        ]:
            tick = time.perf_counter()
            try:
                response = await client.get(url, params=params)
                response.raise_for_status()
                result = response.json()
                if name == 'Search JSON':
                    print(name, ':', len(result.get('results', [])), 'results', round(time.perf_counter() - tick, 2), 's')
                else:
                    print(name, ':', json.dumps(result, indent=2))
            except Exception as exc:
                print(name, ': unavailable —', str(exc))
    print('Memory: memory_pressure; sysctl vm.swapusage')
    print('Voice validation: ./scripts/smoke-audio /path/to/recording.wav')


if __name__ == '__main__':
    asyncio.run(main())
