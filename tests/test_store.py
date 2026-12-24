import tempfile
import unittest
from pathlib import Path
from stickyflow.store import Store

class StoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.store=Store(Path(self.tmp.name)/'notes.db'); self.addCleanup(self.store.close)
    def test_note_lifecycle_search_and_restore(self):
        nid=self.store.create('Meeting','Discuss plans','mint')
        self.store.update(nid,category='Work',tags='urgent',pinned=1)
        self.assertEqual(len(self.store.list('pinned',query='urgent')),1)
        self.assertEqual(self.store.categories(),['Work'])
        self.store.update(nid,status='trash')
        self.assertFalse(self.store.list())
        self.assertEqual(len(self.store.list('trash')),1)
        self.store.update(nid,status='active')
        self.assertEqual(self.store.get(nid)['body'],'Discuss plans')
    def test_tasks_duplicate(self):
        nid=self.store.create('Tasks',kind='todo')
        tid=self.store.add_task(nid,'Buy milk')
        self.store.update_task(tid,done=1)
        duplicate=self.store.duplicate(nid)
        self.assertEqual(self.store.tasks(duplicate)[0]['done'],1)
        self.store.delete_task(tid)
        self.assertEqual(self.store.tasks(nid),[])
    def test_export_import_backup(self):
        self.store.create('Portable','Offline')
        export=Path(self.tmp.name)/'export.json'; backup=Path(self.tmp.name)/'backup.db'
        self.store.export_json(export); self.store.backup(backup)
        self.store.delete_permanently(1)
        self.assertEqual(self.store.import_json(export),1)
        self.store.restore(backup)
        self.assertEqual(len(self.store.list()),1)
        self.assertEqual(self.store.list()[0]['title'],'Portable')
    def test_permissions_and_migration(self):
        self.assertEqual(self.store.path.stat().st_mode & 0o777,0o600)
        self.assertEqual(self.store.db.execute('PRAGMA user_version').fetchone()[0],3)
        self.assertEqual(self.store.db.execute('PRAGMA integrity_check').fetchone()[0],'ok')
if __name__=='__main__': unittest.main()
