import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from stickyflow.reminders import parse_local, next_due
from stickyflow.transfer import export_text, export_markdown, import_text
from stickyflow.store import Store

class FeatureTests(unittest.TestCase):
    def test_reminder_repeat(self):
        current=datetime(2026,12,24,10,0,tzinfo=timezone.utc)
        self.assertEqual(next_due('2026-12-23T09:00+00:00','daily',current),'2026-12-25T09:00+00:00')
        self.assertEqual(next_due('2026-12-23T09:00+00:00','weekly',current),'2026-12-30T09:00+00:00')
        self.assertIsNone(next_due('2026-12-23T09:00+00:00','none',current))
        self.assertIn('T',parse_local('2026-12-24 17:30'))
    def test_text_transfers(self):
        with tempfile.TemporaryDirectory() as root:
            note={'title':'Ideas','body':'First line'}
            txt=Path(root)/'note.txt'; md=Path(root)/'note.md'
            export_text(note,txt); export_markdown(note,md,[{'text':'Finish','done':0}])
            self.assertIn('First line',txt.read_text())
            self.assertIn('- [ ] Finish',md.read_text())
            self.assertEqual(import_text(txt)[1],txt.read_text())
    def test_trash_cleanup_and_reorder(self):
        with tempfile.TemporaryDirectory() as root:
            store=Store(Path(root)/'notes.db')
            try:
                nid=store.create('Tasks',kind='todo')
                first=store.add_task(nid,'First'); second=store.add_task(nid,'Second')
                store.reorder_task(second,-1)
                self.assertEqual(store.tasks(nid)[0]['id'],second)
                store.update(nid,status='trash')
                store.db.execute("UPDATE notes SET updated_at='2020-01-01T00:00:00+00:00' WHERE id=?",(nid,)); store.db.commit()
                self.assertEqual(store.cleanup_trash(30),1)
            finally: store.close()
if __name__=='__main__': unittest.main()
