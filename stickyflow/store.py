"""SQLite persistence, migration, search, and portable backups."""
from __future__ import annotations
import json
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

COLORS = ('yellow', 'mint', 'blue', 'lavender', 'pink', 'peach', 'grey', 'white')

def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec='seconds')

class Store:
    def __init__(self, path: Path | None = None):
        self.path = Path(path or Path(os.environ.get('XDG_DATA_HOME', Path.home() / '.local/share')) / 'stickyflow' / 'notes.db')
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        os.chmod(self.path.parent, 0o700)
        self.db = sqlite3.connect(self.path)
        self.db.row_factory = sqlite3.Row
        self.db.execute('PRAGMA journal_mode=WAL')
        self.db.execute('PRAGMA foreign_keys=ON')
        self._migrate()
        os.chmod(self.path, 0o600)

    def _migrate(self):
        version = self.db.execute('PRAGMA user_version').fetchone()[0]
        if version < 1:
            with self.db:
                self.db.executescript('''
                CREATE TABLE notes (id INTEGER PRIMARY KEY, title TEXT NOT NULL DEFAULT '', body TEXT NOT NULL DEFAULT '', color TEXT NOT NULL DEFAULT 'yellow', category TEXT NOT NULL DEFAULT '', tags TEXT NOT NULL DEFAULT '', kind TEXT NOT NULL DEFAULT 'note', pinned INTEGER NOT NULL DEFAULT 0, favorite INTEGER NOT NULL DEFAULT 0, status TEXT NOT NULL DEFAULT 'active', reminder_at TEXT, repeat_rule TEXT NOT NULL DEFAULT 'none', opened INTEGER NOT NULL DEFAULT 0, width INTEGER NOT NULL DEFAULT 360, height INTEGER NOT NULL DEFAULT 420, position INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
                CREATE INDEX notes_status_updated ON notes(status, updated_at DESC);
                CREATE INDEX notes_category ON notes(category);
                CREATE INDEX notes_reminder ON notes(reminder_at);
                CREATE TABLE tasks (id INTEGER PRIMARY KEY, note_id INTEGER NOT NULL REFERENCES notes(id) ON DELETE CASCADE, text TEXT NOT NULL, done INTEGER NOT NULL DEFAULT 0, position INTEGER NOT NULL DEFAULT 0, reminder_at TEXT);
                CREATE INDEX tasks_note_position ON tasks(note_id, position);
                CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
                PRAGMA user_version=1;
                ''')
        if version < 2:
            with self.db:
                self.db.executescript('''
                CREATE VIRTUAL TABLE IF NOT EXISTS notes_fts USING fts5(title, body, tags, category, content='notes', content_rowid='id');
                INSERT INTO notes_fts(notes_fts) VALUES('rebuild');
                CREATE TRIGGER IF NOT EXISTS notes_ai AFTER INSERT ON notes BEGIN INSERT INTO notes_fts(rowid,title,body,tags,category) VALUES(new.id,new.title,new.body,new.tags,new.category); END;
                CREATE TRIGGER IF NOT EXISTS notes_ad AFTER DELETE ON notes BEGIN INSERT INTO notes_fts(notes_fts,rowid,title,body,tags,category) VALUES('delete',old.id,old.title,old.body,old.tags,old.category); END;
                CREATE TRIGGER IF NOT EXISTS notes_au AFTER UPDATE ON notes BEGIN INSERT INTO notes_fts(notes_fts,rowid,title,body,tags,category) VALUES('delete',old.id,old.title,old.body,old.tags,old.category); INSERT INTO notes_fts(rowid,title,body,tags,category) VALUES(new.id,new.title,new.body,new.tags,new.category); END;
                PRAGMA user_version=2;
                ''')
        if version < 3:
            with self.db:
                self.db.executescript("ALTER TABLE notes ADD COLUMN formatting TEXT NOT NULL DEFAULT '[]'; PRAGMA user_version=3;")

    def close(self):
        self.db.close()

    def create(self, title: str = '', body: str = '', color: str = 'yellow', kind: str = 'note') -> int:
        stamp = now()
        position = self.db.execute('SELECT COALESCE(MAX(position),-1)+1 FROM notes').fetchone()[0]
        with self.db:
            cur = self.db.execute('INSERT INTO notes(title,body,color,kind,position,created_at,updated_at) VALUES(?,?,?,?,?,?,?)', (title, body, color if color in COLORS else 'yellow', kind, position, stamp, stamp))
        return cur.lastrowid

    def get(self, note_id: int) -> dict[str, Any] | None:
        row = self.db.execute('SELECT * FROM notes WHERE id=?', (note_id,)).fetchone()
        return dict(row) if row else None

    def update(self, note_id: int, **fields):
        allowed = {'title','body','color','category','tags','kind','pinned','favorite','status','reminder_at','repeat_rule','opened','width','height','position','formatting'}
        fields = {k: v for k, v in fields.items() if k in allowed}
        if 'color' in fields and fields['color'] not in COLORS: raise ValueError('Invalid note color')
        fields['updated_at'] = now()
        with self.db:
            self.db.execute('UPDATE notes SET ' + ', '.join(f'{k}=?' for k in fields) + ' WHERE id=?', (*fields.values(), note_id))

    def list(self, section='all', query='', category='', color='', sort='updated') -> list[dict[str, Any]]:
        clauses = ["status='active'"]
        args: list[Any] = []
        if section == 'trash': clauses = ["status='trash'"]
        elif section == 'archive': clauses = ["status='archive'"]
        elif section == 'pinned': clauses.append('pinned=1')
        elif section == 'favorites': clauses.append('favorite=1')
        elif section == 'todo': clauses.append("kind='todo'")
        elif section == 'reminders': clauses.append('reminder_at IS NOT NULL')
        if query:
            clauses.append('(title LIKE ? OR body LIKE ? OR tags LIKE ? OR category LIKE ?)')
            args += [f'%{query}%'] * 4
        if category:
            clauses.append('category=?'); args.append(category)
        if color:
            clauses.append('color=?'); args.append(color)
        order = {'updated':'pinned DESC, updated_at DESC','title':'title COLLATE NOCASE ASC','created':'created_at DESC','custom':'position ASC, updated_at DESC'}.get(sort, 'updated_at DESC')
        return [dict(x) for x in self.db.execute('SELECT * FROM notes WHERE ' + ' AND '.join(clauses) + ' ORDER BY ' + order, args)]

    def categories(self) -> list[str]:
        return [r[0] for r in self.db.execute("SELECT DISTINCT category FROM notes WHERE category<>'' AND status='active' ORDER BY category COLLATE NOCASE")]

    def duplicate(self, note_id: int) -> int:
        note = self.get(note_id)
        if not note: raise KeyError(note_id)
        new_id = self.create(note['title'] + ' copy', note['body'], note['color'], note['kind'])
        self.update(new_id, category=note['category'], tags=note['tags'], formatting=note['formatting'])
        for task in self.tasks(note_id): self.add_task(new_id, task['text'], bool(task['done']))
        return new_id

    def tasks(self, note_id: int) -> list[dict[str, Any]]:
        return [dict(x) for x in self.db.execute('SELECT * FROM tasks WHERE note_id=? ORDER BY position,id', (note_id,))]

    def add_task(self, note_id: int, text: str, done=False) -> int:
        pos = self.db.execute('SELECT COALESCE(MAX(position),-1)+1 FROM tasks WHERE note_id=?', (note_id,)).fetchone()[0]
        with self.db:
            cur = self.db.execute('INSERT INTO tasks(note_id,text,done,position) VALUES(?,?,?,?)', (note_id,text,int(done),pos))
        self.update(note_id)
        return cur.lastrowid

    def update_task(self, task_id: int, **fields):
        fields = {k:v for k,v in fields.items() if k in {'text','done','position','reminder_at'}}
        if not fields: return
        row = self.db.execute('SELECT note_id FROM tasks WHERE id=?', (task_id,)).fetchone()
        if not row: return
        with self.db:
            self.db.execute('UPDATE tasks SET ' + ', '.join(f'{k}=?' for k in fields) + ' WHERE id=?', (*fields.values(), task_id))
        self.update(row[0])

    def delete_task(self, task_id: int):
        row = self.db.execute('SELECT note_id FROM tasks WHERE id=?', (task_id,)).fetchone()
        if row:
            with self.db: self.db.execute('DELETE FROM tasks WHERE id=?', (task_id,))
            self.update(row[0])

    def delete_permanently(self, note_id: int):
        with self.db: self.db.execute('DELETE FROM notes WHERE id=?', (note_id,))

    def setting(self, key: str, default=None):
        row = self.db.execute('SELECT value FROM settings WHERE key=?', (key,)).fetchone()
        return json.loads(row[0]) if row else default

    def set_setting(self, key: str, value):
        with self.db: self.db.execute('INSERT INTO settings VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value', (key,json.dumps(value)))

    def export_json(self, path: Path):
        data = {'format':'stickyflow','version':1,'notes':[],'settings':{r['key']:json.loads(r['value']) for r in self.db.execute('SELECT * FROM settings')}}
        for note in self.db.execute('SELECT * FROM notes'):
            item = dict(note); item['tasks'] = self.tasks(item['id']); data['notes'].append(item)
        Path(path).write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding='utf-8')

    def import_json(self, path: Path) -> int:
        data = json.loads(Path(path).read_text(encoding='utf-8'))
        if data.get('format') != 'stickyflow' or not isinstance(data.get('notes'), list): raise ValueError('Not a StickyFlow export')
        count = 0
        for item in data['notes']:
            nid = self.create(str(item.get('title','')),str(item.get('body','')),str(item.get('color','yellow')),str(item.get('kind','note')))
            self.update(nid, category=str(item.get('category','')), tags=str(item.get('tags','')), pinned=int(bool(item.get('pinned'))), favorite=int(bool(item.get('favorite'))), status=item.get('status','active'), reminder_at=item.get('reminder_at'), repeat_rule=item.get('repeat_rule','none'), formatting=str(item.get('formatting','[]')))
            for task in item.get('tasks',[]): self.add_task(nid,str(task.get('text','')),bool(task.get('done')))
            count += 1
        return count

    def backup(self, path: Path):
        destination = sqlite3.connect(path)
        try: self.db.backup(destination)
        finally: destination.close()
        os.chmod(path, 0o600)

    def restore(self, path: Path):
        source = sqlite3.connect(f'file:{Path(path)}?mode=ro', uri=True)
        try:
            if source.execute('PRAGMA integrity_check').fetchone()[0] != 'ok': raise ValueError('Backup is damaged')
            if source.execute('PRAGMA user_version').fetchone()[0] not in (1, 2, 3): raise ValueError('Unsupported backup version')
            source.backup(self.db)
        finally: source.close()
        self._migrate()

    def cleanup_trash(self, days: int) -> int:
        """Permanently remove trashed notes older than the retention period."""
        if days < 1: return 0
        from datetime import timedelta
        cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat(timespec='seconds')
        with self.db:
            cursor = self.db.execute("DELETE FROM notes WHERE status='trash' AND updated_at < ?", (cutoff,))
        return cursor.rowcount

    def reorder_task(self, task_id: int, direction: int):
        row = self.db.execute('SELECT id,note_id,position FROM tasks WHERE id=?', (task_id,)).fetchone()
        if not row: return
        other = self.db.execute('SELECT id,position FROM tasks WHERE note_id=? AND position ' + ('<' if direction < 0 else '>') + ' ? ORDER BY position ' + ('DESC' if direction < 0 else 'ASC') + ' LIMIT 1', (row['note_id'],row['position'])).fetchone()
        if not other: return
        with self.db:
            self.db.execute('UPDATE tasks SET position=? WHERE id=?', (other['position'],task_id))
            self.db.execute('UPDATE tasks SET position=? WHERE id=?', (row['position'],other['id']))
        self.update(row['note_id'])

    def clear_completed(self, note_id: int) -> int:
        with self.db:
            cursor = self.db.execute('DELETE FROM tasks WHERE note_id=? AND done=1',(note_id,))
        if cursor.rowcount: self.update(note_id)
        return cursor.rowcount

    def reorder_note(self, note_id: int, direction: int):
        row = self.db.execute('SELECT id,position FROM notes WHERE id=?',(note_id,)).fetchone()
        if not row: return
        other = self.db.execute("SELECT id,position FROM notes WHERE status='active' AND position " + ('<' if direction < 0 else '>') + ' ? ORDER BY position ' + ('DESC' if direction < 0 else 'ASC') + ' LIMIT 1',(row['position'],)).fetchone()
        if not other: return
        with self.db:
            self.db.execute('UPDATE notes SET position=? WHERE id=?',(other['position'],note_id))
            self.db.execute('UPDATE notes SET position=? WHERE id=?',(row['position'],other['id']))
