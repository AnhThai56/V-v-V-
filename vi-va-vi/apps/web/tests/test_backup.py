"""Sao lưu SQLite: bản sao đọc lại được đúng dữ liệu, giữ đúng số bản, báo rõ khi thiếu tệp."""
import sqlite3
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

from django.core.management import call_command
from django.test import SimpleTestCase, TestCase

from apps.ai.models import AIJob
from apps.accounts.management.commands.backup_db import backup_sqlite


class Backup(SimpleTestCase):
    def make_db(self, folder):
        path = Path(folder) / 'db.sqlite3'
        con = sqlite3.connect(path)
        con.execute('PRAGMA journal_mode=WAL')
        con.execute('CREATE TABLE gia (ten TEXT, vnd INTEGER)')
        con.executemany('INSERT INTO gia VALUES (?, ?)', [('Ba rọi heo', 150000), ('Rau muống', 16667)])
        con.commit()
        con.close()
        return path

    def test_copy_is_readable_and_old_ones_are_pruned(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = self.make_db(tmp)
            t0 = datetime(2026, 11, 28, 3, 0, 0)
            made = [backup_sqlite(src, Path(tmp) / 'bk', keep=3, now=t0 + timedelta(days=i)) for i in range(5)]
            left = sorted(p.name for p in (Path(tmp) / 'bk').glob('vivavi-*.sqlite3'))
            self.assertEqual(left, sorted(p.name for p in made[-3:]))            # 3 bản mới nhất còn lại
            con = sqlite3.connect(made[-1])
            try:
                self.assertEqual(con.execute('SELECT ten, vnd FROM gia ORDER BY vnd').fetchall(), [('Rau muống', 16667), ('Ba rọi heo', 150000)])
            finally:
                con.close()

    def test_missing_database_is_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesMessage(FileNotFoundError, 'Không thấy tệp'):
                backup_sqlite(Path(tmp) / 'khong-co.sqlite3', Path(tmp) / 'bk')


class AiCleanupCommand(TestCase):
    def test_marks_unfinished_jobs(self):
        from django.contrib.auth import get_user_model
        user = get_user_model().objects.create_user('nv9', 'nv9@example.com', 'pw-Test-12345')
        job = AIJob.objects.create(user=user, kind='price_refresh', status='running')
        call_command('ai_cleanup', '--minutes', '0', verbosity=0)
        job.refresh_from_db()
        self.assertEqual(job.status, 'error')
