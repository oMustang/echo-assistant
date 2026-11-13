"""Validated allocation profiles, separate from model identity."""
import hashlib
import json
from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class Profile:
    context: int = 4096
    output: int = 512
    batch: int = 512
    microbatch: int = 256
    kv_k: str = "q8_0"
    kv_v: str = "q8_0"
    cache_ram_mib: int = 512
    load_mode: str = "mmap"
    sleep_idle_seconds: int = -1

    def __post_init__(self):
        if self.context not in (4096, 8192, 16384, 32768, 65536):
            raise ValueError("Unsupported experimental context capacity")
        if not 64 <= self.output < self.context - 1024:
            raise ValueError("Output reserve leaves insufficient input capacity")
        if not 1 <= self.microbatch <= self.batch <= 2048:
            raise ValueError("Require 1 <= microbatch <= batch <= 2048")
        if any(k not in ('f16', 'q8_0', 'q5_0', 'q4_0') for k in (self.kv_k, self.kv_v)):
            raise ValueError("Unsupported cache precision")
        if not 0 <= self.cache_ram_mib <= 2048 or self.load_mode != 'mmap':
            raise ValueError("Require bounded host cache and mmap loading")
        if self.sleep_idle_seconds != -1 and self.sleep_idle_seconds < 60:
            raise ValueError("Idle sleep must be disabled or at least 60 seconds")

    def values(self):
        return asdict(self)

    def sha256(self):
        return hashlib.sha256(json.dumps(self.values(), sort_keys=True).encode()).hexdigest()


PRESETS = {
    'q8-4096': Profile(),
    'q8-4096-u512': Profile(microbatch=512),
    'q8-4096-cache2048': Profile(cache_ram_mib=2048),
    'q8-4096-cache1024': Profile(cache_ram_mib=1024),
    'f16-4096': Profile(kv_k='f16', kv_v='f16'),
    'q8-4096-b256': Profile(batch=256),
    **{f'q8-{n}': Profile(context=n) for n in (8192, 16384, 32768, 65536)},
    'q4-32768': Profile(context=32768, kv_k='q4_0', kv_v='q4_0'),
    'q4-65536': Profile(context=65536, kv_k='q4_0', kv_v='q4_0'),
}


def from_manifest(manifest):
    return Profile(**manifest.get('profile', {k: manifest[k] for k in
        ('context', 'output', 'kv_k', 'kv_v', 'cache_ram_mib') if k in manifest}))
