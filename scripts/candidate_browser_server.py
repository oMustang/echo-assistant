"""Owned, isolated browser evaluation; requires an already running diagnostic LLM."""
import json,os,sqlite3
from pathlib import Path
import uvicorn
from im.app import create_app
from im.voice import QWEN_DESIGN
ROOT=Path('benchmark-results/runtime-search-20261113/browser-isolated')
def main():
 with sqlite3.connect('file:/Users/dashspencer/Library/Application Support/InnerMonologue/testing/im.sqlite3?mode=ro',uri=True) as c:
  settings={k:json.loads(v) for k,v in c.execute('SELECT key,value FROM settings')};prompt=c.execute('SELECT text FROM prompt_versions ORDER BY id DESC LIMIT 1').fetchone()[0]
 os.environ['IM_SEARCH_PROVIDER']='parallel'
 app=create_app(ROOT);settings.update(tts_model=QWEN_DESIGN,voice='soft-american',auto_speak=True)
 # Benchmark-only sampler keys are not user-facing Settings fields.
 settings.pop('temperature',None);settings.pop('seed',None)
 app.state.db.run("DELETE FROM settings WHERE key IN ('temperature','seed')")
 app.state.db.save_settings(settings);app.state.db.run('INSERT INTO prompt_versions(text,model) VALUES(?,?)',(prompt,'echo'))
 uvicorn.run(app,host='127.0.0.1',port=8765,log_level='warning',timeout_graceful_shutdown=5)
if __name__=='__main__':main()
