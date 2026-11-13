"""Private local backup: Git history plus consistent SQLite and local config."""
import hashlib,json,shutil,sqlite3,subprocess,tarfile
from datetime import datetime,timezone
from pathlib import Path
from im.config import data_dir

root=Path(__file__).resolve().parents[1]
out=root/'local-backups'/datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S-%f')
out.mkdir(parents=True,mode=0o700);out.parent.chmod(0o700)
subprocess.run(['git','bundle','create',str(out/'source.bundle'),'--all'],cwd=root,check=True)
files=subprocess.check_output(['git','ls-files','--cached','--others','--exclude-standard','-z'],cwd=root).decode().split('\0')
with tarfile.open(out/'working-tree.tar.gz','w:gz') as archive:
    for name in dict.fromkeys(files):
        if name and (root/name).is_file():archive.add(root/name,arcname=name,recursive=False)
source=data_dir()/'im.sqlite3'
if source.exists():
    with sqlite3.connect(source.as_uri()+'?mode=ro',uri=True) as src,sqlite3.connect(out/'im.sqlite3') as dst:src.backup(dst)
for name in ['.env','search-config/settings.yml']:
    source=root/name
    if source.exists():
        target=out/name;target.parent.mkdir(parents=True,exist_ok=True,mode=0o700);shutil.copy2(source,target);target.chmod(0o600)
manifest={'utc':datetime.now(timezone.utc).isoformat(),'commit':subprocess.check_output(['git','rev-parse','HEAD'],cwd=root,text=True).strip(),'files':{str(p.relative_to(out)):hashlib.sha256(p.read_bytes()).hexdigest() for p in out.rglob('*') if p.is_file()},'restore':'Restore history with git clone source.bundle and current source from working-tree.tar.gz. With Echo stopped, preserve current data then restore im.sqlite3 into its data directory; do not restore stale -wal/-shm files. Local models and voice assets are not duplicated or changed.'}
(out/'manifest.json').write_text(json.dumps(manifest,indent=2))
for p in out.rglob('*'):
    if p.is_file():p.chmod(0o600)
print(out)
