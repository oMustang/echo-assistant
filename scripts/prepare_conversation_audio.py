"""Explicit pinned model preparation. Runtime never downloads speech models."""
import hashlib,json
from pathlib import Path
from huggingface_hub import snapshot_download
from im.config import data_dir
from im.voice import REVISIONS

def main():
    records={}
    for repo,revision in REVISIONS.items():
        print('Preparing',repo,revision,flush=True)
        path=Path(snapshot_download(repo,revision=revision,allow_patterns=['*.json','*.safetensors','*.txt','*.model','*.tiktoken']))
        files={}
        for file in sorted(path.rglob('*')):
            if file.is_file():
                digest=hashlib.sha256()
                with file.open('rb') as f:
                    for block in iter(lambda:f.read(8*1024*1024),b''):digest.update(block)
                files[str(file.relative_to(path))]=dict(bytes=file.stat().st_size,sha256=digest.hexdigest())
        records[repo]=dict(revision=revision,files=files)
    root=data_dir();root.mkdir(exist_ok=True,parents=True)
    (root/'conversation-audio-prepared.json').write_text(json.dumps(records,indent=2))
    print('Prepared local streaming speech models. Microphone accuracy still requires real speech.')
if __name__=='__main__':main()
