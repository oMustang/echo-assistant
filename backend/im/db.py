import sqlite3, json
from pathlib import Path
from .config import DEFAULTS
from .context import clean_answer, ContentFilter


class DB:
    def __init__(self, root):
        self.root = root
        root.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.path = root / "im.sqlite3"
        with self.connect() as c:
            c.executescript(Path(__file__).with_name("migration.sql").read_text())

        self.path.chmod(0o600)

    def recover_interrupted(self):
        self.run("UPDATE messages SET status='interrupted' WHERE status IN ('generating','pending')")

    def connect(self):
        c = sqlite3.connect(self.path, timeout=10)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA foreign_keys=ON")
        c.execute("PRAGMA journal_mode=WAL")
        return c

    def rows(self, sql, args=()):
        with self.connect() as c:
            return [dict(x) for x in c.execute(sql, args).fetchall()]

    def one(self, sql, args=()):
        rows = self.rows(sql, args)
        return rows[0] if rows else None

    def run(self, sql, args=()):
        with self.connect() as c:
            c.execute(sql, args)

    def settings(self):
        return DEFAULTS | {
            x["key"]: json.loads(x["value"])
            for x in self.rows("SELECT * FROM settings")
        }

    def save_settings(self, values):
        with self.connect() as c:
            for k, v in values.items():
                c.execute(
                    "INSERT OR REPLACE INTO settings VALUES(?,?)", (k, json.dumps(v))
                )

    def prompt(self):
        return self.one("SELECT * FROM prompt_versions ORDER BY id DESC LIMIT 1")

    def messages(self, cid, include_native=False):
        rows = self.rows(
            "SELECT m.*,p.packet AS context_packet FROM messages m LEFT JOIN message_context p ON p.message_id=m.id WHERE conversation_id=? ORDER BY m.rowid", (cid,))
        source_rows = self.rows("SELECT s.*,p.input_excerpt FROM sources s JOIN messages m ON m.id=s.message_id LEFT JOIN source_passages p ON p.message_id=s.message_id AND p.number=s.number WHERE m.conversation_id=? ORDER BY s.number", (cid,))
        by_message = {}
        for source in source_rows:
            by_message.setdefault(source['message_id'], []).append({k:source[k] for k in ('number','url','title','excerpt','snippet_only','retrieved','input_excerpt')})
        for m in rows:
            if m["role"] == "assistant" and ContentFilter.marker.search(m["text"]):
                m["text"] = clean_answer(m["text"])
            m["sources"] = by_message.get(m['id'], [])
        if include_native:
            exchanges = {x['message_id']:json.loads(x['payload']) for x in self.rows(
                'SELECT e.* FROM model_exchanges e JOIN messages m ON m.id=e.message_id WHERE m.conversation_id=? AND m.status=?', (cid, 'complete'))}
            for m in rows:
                if m['id'] in exchanges:
                    m['model_exchange'] = exchanges[m['id']]
        return rows
