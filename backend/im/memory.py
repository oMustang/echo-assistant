"""User-fact recall plus separate, source-linked past-assistant research records."""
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

    def retrieve(self, text, cid, exclude=(), include_archive=True):
        words = terms(text)
        if not words:
            return []
        query = ' OR '.join('"'+w.replace('"','""')+'"' for w in words)
        rows = []
        if include_archive:
            rows = self.db.rows('SELECT message_id AS id,text FROM recall_fts WHERE recall_fts MATCH ? AND conversation_id=? AND message_id NOT IN (SELECT message_id FROM revoked_recall) ORDER BY bm25(recall_fts) LIMIT 12',(query,cid))
        # Cross-chat recall is explicit-save only. Literal matches, never inferred facts.
        saved = self.db.rows("SELECT s.id,s.text FROM saved_memories s JOIN recall_fts f ON f.message_id=s.source_message_id WHERE recall_fts MATCH ? ORDER BY s.created DESC LIMIT 3", (query,))
        return (saved + ([r for r in rows if r['id'] not in exclude] if include_archive else []))[:3]

    def research(self, text, cid):
        """Read-only, same-chat records derived from completed sourced answers.

        The existing archive is authoritative. No generated summary, duplicate
        memory table, cross-chat disclosure or stale entity survives deletion.
        """
        from .context import clean_answer
        from .retrieval_router import supported_entity
        if not re.search(r'(?i)\b(recommend\w*|suggest\w*|which|what|their|its|that place|there|it)\b', text):
            return []
        rows = self.db.rows('''SELECT m.id,m.text,m.turn_id,u.text AS question
            FROM messages m JOIN messages u ON u.turn_id=m.turn_id AND u.role='user'
            WHERE m.conversation_id=? AND m.role='assistant' AND m.status='complete'
            AND NOT EXISTS(SELECT 1 FROM revoked_recall WHERE message_id IN (m.id,u.id))
            AND EXISTS(SELECT 1 FROM sources WHERE message_id=m.id)
            ORDER BY m.rowid DESC LIMIT 40''', (cid,))
        wanted=set(terms(text))-{'recommend','recommended','suggest','suggested','which','their','hours','address','place'}
        records=[]
        for index, row in enumerate(rows):
            sources=self.db.rows('SELECT number,title,url,excerpt,retrieved,snippet_only FROM sources WHERE message_id=? ORDER BY number LIMIT 4',(row['id'],))
            answer=clean_answer(row['text'])
            entity=supported_entity(answer,sources)
            score=len(wanted & set(terms(row['question']+' '+answer)))
            record=dict(id=row['id'],kind='research',entity=entity,sources=sources,
                text=f"Earlier answer: {answer[:220]}. Originating question: {row['question'][:100]}. Source-backed entity: {entity or 'unresolved'}.")
            records.append((score,-index,record))
        if not records:return []
        best=max(records,key=lambda r:(r[0],r[1]))
        # No unrelated research on arbitrary factual questions.
        referential=bool(re.search(r'(?i)\b(recommend\w*|suggest\w*|their|its|that place|there|it)\b',text))
        return [best[2]] if best[0] or referential else []
