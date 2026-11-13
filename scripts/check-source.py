"""Check staged source for known private-file paths and credential formats."""
import re,subprocess,sys
from pathlib import PurePosixPath
names=subprocess.check_output(['git','diff','--cached','--name-only','--diff-filter=ACMR','-z']).decode().split('\0')
fail=[]
for name in filter(None,names):
    parts=PurePosixPath(name).parts
    if parts[0] in {'.tools','.aws','.codex','local-backups','patch-backups','benchmark-results','search-config','data','exports','memory'} or name=='.env' or re.search(r'\.(?:sqlite\w*|db|pem|key|safetensors|gguf)$',name):
        fail.append(name);continue
    data=subprocess.check_output(['git','show',':'+name])
    if any(re.search(pattern,data) for pattern in [rb'gh[pousr]_[A-Za-z0-9]{30,}',rb'github_pat_[A-Za-z0-9_]{30,}',rb'-----BEGIN [A-Z ]*PRIVATE KEY-----',rb'AKIA[0-9A-Z]{16}']):fail.append(name)
if fail:
    print('Private-file or credential-pattern flags; not committing:',', '.join(fail));sys.exit(1)
print('Staged source checks passed. Private runtime data remains local.')
