"""Local lexical recall, attributed to user messages. Never indexes assistant claims."""
import re
import uuid
from pathlib import Path

STOP = set('a an the is are my i me you what was were do does can could it this that remember save please about tell to of in for and with have had from how'.split())

def terms(text):
    return list(dict.fromkeys(w for w in re.findall(r'[\w-]+', text.lower()) if len(w)>2 and w not in STOP))[:12]

class Memory:
    def __init__(self, db):
        self.db = db

    def save_explicit(self, text, message_id):
        match = re.match(r'(?is)^\s*(?:remember(?:\s+that)?|save (?:this|to memory))\s*[:,-]?\s+(.+)', text)
        if not match:
            return None
        value = match[1].strip()
        mid = str(uuid.uuid4())
        self.db.run('INSERT INTO saved_memories(id,text,source_message_id) VALUES(?,?,?)', (mid,value,message_id))
        self.export()
        return mid

    def export(self):
        directory = self.db.root / 'memory'
        directory.mkdir(exist_ok=True, mode=0o700)
        output = directory / 'saved.md'
        tmp = directory / 'saved.tmp'
        rows = self.db.rows('SELECT * FROM saved_memories ORDER BY created,id')
        tmp.write_text('# Saved user statements\n\n' + '\n\n'.join(f"## {r['id']}\n{r['text']}\nSource: {r['source_message_id']}" for r in rows))
        tmp.chmod(0o600)
        tmp.replace(output)

    def retrieve(self, text, cid, exclude=()):
        words = terms(text)
        if not words:
            return []
        query = ' OR '.join('"'+w.replace('"','""')+'"' for w in words)
        rows = self.db.rows('SELECT message_id AS id,text FROM recall_fts WHERE recall_fts MATCH ? AND conversation_id=? AND message_id NOT IN (SELECT message_id FROM revoked_recall) ORDER BY bm25(recall_fts) LIMIT 12',(query,cid))
        # Cross-chat recall is explicit-save only. Literal matches, never inferred facts.
        saved = self.db.rows("SELECT s.id,s.text FROM saved_memories s JOIN recall_fts f ON f.message_id=s.source_message_id WHERE recall_fts MATCH ? ORDER BY s.created DESC LIMIT 3", (query,))
        return (saved + [r for r in rows if r['id'] not in exclude])[:3]
