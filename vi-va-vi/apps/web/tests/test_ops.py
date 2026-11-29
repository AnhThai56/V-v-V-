"""Phần vận hành khi chạy thật: kiểm tra sức khỏe, chuyển hướng HTTPS, cơ sở dữ liệu từ biến môi trường, việc nền bị bỏ dở, nạp danh mục khi khởi động."""
import os
from datetime import timedelta
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import SimpleTestCase, TestCase, override_settings
from django.utils import timezone

from apps.ai import services
from apps.ai.models import AIJob
from apps.catalog.models import Ingredient
from config.settings import database_from_env


class Healthz(TestCase):
    def test_ok_when_database_answers(self):
        r = self.client.get('/healthz/')
        self.assertEqual((r.status_code, r.json()), (200, {'ok': True, 'db': True}))
        self.assertIn('no-cache', r['Cache-Control'])

    def test_503_when_database_fails(self):
        with mock.patch('apps.web.views.connection') as conn:
            conn.cursor.side_effect = RuntimeError('mất kết nối')
            r = self.client.get('/healthz/')
        self.assertEqual((r.status_code, r.json()['ok']), (503, False))

    @override_settings(SECURE_SSL_REDIRECT=True, SECURE_REDIRECT_EXEMPT=[r'^healthz/$'])
    def test_https_redirect_everywhere_except_healthz(self):
        r = self.client.get('/dang-nhap/')
        self.assertEqual((r.status_code, r['Location']), (301, 'https://testserver/dang-nhap/'))
        self.assertEqual(self.client.get('/healthz/').status_code, 200)               # Docker hỏi sức khỏe qua HTTP thường
        self.assertEqual(self.client.get('/dang-nhap/', secure=True).status_code, 200)


class DatabaseFromEnv(SimpleTestCase):
    def env(self, **kw):
        return mock.patch.dict(os.environ, {'DATABASE_URL': '', 'DJANGO_DB_PATH': '', **kw})

    def test_default_is_sqlite_with_wal(self):
        with self.env():
            db = database_from_env()
        self.assertEqual(db['ENGINE'], 'django.db.backends.sqlite3')
        self.assertIn('journal_mode=WAL', db['OPTIONS']['init_command'])

    def test_sqlite_path_from_env(self):
        with self.env(DJANGO_DB_PATH='/data/vivavi.sqlite3'):
            self.assertEqual(database_from_env()['NAME'], '/data/vivavi.sqlite3')

    def test_postgres_url_with_escaped_password(self):
        with self.env(DATABASE_URL='postgres://vivavi:p%40ss%2Fw%3Ard@db.internal:5433/vivavi_prod?sslmode=require'):
            db = database_from_env()
        self.assertEqual((db['ENGINE'], db['NAME'], db['USER'], db['PASSWORD'], db['HOST'], db['PORT']),
                         ('django.db.backends.postgresql', 'vivavi_prod', 'vivavi', 'p@ss/w:rd', 'db.internal', '5433'))
        self.assertEqual(db['OPTIONS'], {'sslmode': 'require'})

    def test_unsupported_scheme_is_refused(self):
        with self.env(DATABASE_URL='mysql://u:p@h/db'):
            with self.assertRaisesMessage(RuntimeError, 'postgres://'):
                database_from_env()


class StaleJobs(TestCase):
    def test_only_old_unfinished_jobs_are_failed(self):
        user = get_user_model().objects.create_user('nv', 'nv@example.com', 'pw-Test-12345')
        old_run = AIJob.objects.create(user=user, kind='price_refresh', status='running')
        old_queue = AIJob.objects.create(user=user, kind='price_refresh', status='queued')
        fresh = AIJob.objects.create(user=user, kind='price_refresh', status='running')
        done = AIJob.objects.create(user=user, kind='price_refresh', status='done')
        AIJob.objects.filter(pk__in=[old_run.pk, old_queue.pk, done.pk]).update(created_at=timezone.now() - timedelta(minutes=services.STALE_JOB_MINUTES + 5))
        self.assertEqual(services.fail_stale_jobs(), 2)
        for j in (old_run, old_queue, fresh, done):
            j.refresh_from_db()
        self.assertEqual([j.status for j in (old_run, old_queue, fresh, done)], ['error', 'error', 'running', 'done'])
        self.assertIn('Bị gián đoạn', old_run.error)
        self.assertIsNotNone(old_run.finished_at)


class SeedIfEmpty(TestCase):
    def test_if_empty_never_overwrites_admin_edits(self):
        call_command('seed_catalog', verbosity=0)
        ing = Ingredient.objects.order_by('id').first()
        edited = ing.name + ' (đã sửa ở quản trị)'
        Ingredient.objects.filter(pk=ing.pk).update(name=edited)
        call_command('seed_catalog', '--if-empty', verbosity=0)
        self.assertEqual(Ingredient.objects.get(pk=ing.pk).name, edited)
        call_command('seed_catalog', verbosity=0)                                      # chạy thường thì nạp lại theo tệp seed
        self.assertNotEqual(Ingredient.objects.get(pk=ing.pk).name, edited)

    def test_if_empty_seeds_an_empty_database(self):
        self.assertEqual(Ingredient.objects.count(), 0)
        call_command('seed_catalog', '--if-empty', verbosity=0)
        self.assertGreater(Ingredient.objects.count(), 50)
