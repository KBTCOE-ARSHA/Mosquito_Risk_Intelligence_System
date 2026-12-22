"""Real app authorization with an isolated session store and stub database."""
import importlib.util
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch

import httpx
from fastapi import FastAPI

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from operator_session import COOKIE, OperatorSessions

TOKEN = 'synthetic-operator-token-for-tests-only-0000'
HEADERS = {'X-LunchBox-Session': '1', 'Origin': 'http://localhost'}


class SessionTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp = tempfile.TemporaryDirectory()
        with patch.dict(os.environ, {'EVIDENCE_ROOT': self.temp.name, 'OPERATOR_TOKEN': TOKEN}):
            spec = importlib.util.spec_from_file_location('session_test_app', Path(__file__).resolve().parents[1] / 'app.py')
            self.module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(self.module)
        self.now = 100
        self.module.operator_sessions.clock = lambda: self.now
        self.database = MagicMock()
        self.database.return_value.__enter__.return_value.execute.return_value.fetchall.return_value = []
        self.module.connect = self.database
        # The LunchBox router captured its connect factory at construction time.
        self.db_patch = patch('psycopg.connect', self.database)
        self.db_patch.start()
        self.env_patch = patch.dict(os.environ, {'DATABASE_URL': 'unused-test-database'})
        self.env_patch.start()
        proxy = FastAPI()
        proxy.mount('/api', self.module.app)
        self.client = httpx.AsyncClient(transport=httpx.ASGITransport(proxy), base_url='http://localhost')

    async def asyncTearDown(self):
        await self.client.aclose()
        self.db_patch.stop()
        self.env_patch.stop()
        self.temp.cleanup()

    async def sign_in(self, token=TOKEN):
        return await self.client.post('/api/operator-session', headers={**HEADERS, 'Authorization': f'Bearer {token}'})

    async def test_sign_in_restore_scope_and_sign_out(self):
        self.assertFalse((await self.client.get('/api/operator-session')).json()['authenticated'])
        self.assertEqual((await self.client.get('/api/campuses')).status_code, 401)
        self.assertEqual((await self.sign_in('wrong')).status_code, 401)
        response = await self.sign_in()
        self.assertEqual(response.status_code, 200)
        cookie = response.headers['set-cookie']
        self.assertIn('HttpOnly', cookie)
        self.assertIn('SameSite=strict', cookie)
        self.assertIn('Path=/api', cookie)
        self.assertNotIn('Secure', cookie)  # HTTP is allowed only for local development.
        self.assertNotIn(TOKEN, response.text + cookie)
        self.assertEqual(response.headers['cache-control'], 'no-store')
        saved = self.client.cookies.get(COOKIE)
        self.assertTrue((await self.client.get('/api/operator-session')).json()['authenticated'])
        self.assertEqual((await self.client.get('/api/campuses')).status_code, 200)
        self.assertEqual((await self.client.get('/api/lunchbox/devices?campus_id=00000000-0000-0000-0000-000000000001')).status_code, 200)
        # A browser session never becomes an operator write or generic storage credential.
        for path in ['/api/sites', '/api/lunchbox/devices', '/api/lunchbox/deployments', '/api/lunchbox/observations']:
            self.assertEqual((await self.client.post(path, json={})).status_code, 401, path)
        self.assertEqual((await self.client.get('/api/sites')).status_code, 401)
        self.assertEqual((await self.client.get('/api/campuses', headers={'Authorization': 'Bearer wrong'})).status_code, 401)
        # Existing API clients can still use the operator bearer token.
        self.assertEqual((await self.client.get('/api/sites', headers={'Authorization': f'Bearer {TOKEN}'})).status_code, 200)
        response = await self.client.delete('/api/operator-session', headers=HEADERS)
        self.assertEqual(response.status_code, 200)
        self.assertIsNone(self.client.cookies.get(COOKIE))
        self.assertEqual((await self.client.get('/api/campuses', headers={'Cookie': f'{COOKIE}={saved}'})).status_code, 401)

    async def test_expiry_and_rotation_invalidate_old_sessions(self):
        await self.sign_in()
        old = self.client.cookies.get(COOKIE)
        await self.sign_in()
        self.assertNotEqual(self.client.cookies.get(COOKIE), old)
        self.assertEqual((await self.client.get('/api/campuses', headers={'Cookie': f'{COOKIE}={old}'})).status_code, 401)
        self.now += 8 * 60 * 60
        self.assertFalse((await self.client.get('/api/operator-session')).json()['authenticated'])
        self.assertEqual((await self.client.get('/api/campuses')).status_code, 401)
        self.assertEqual(len(self.module.operator_sessions.records), 0)

    async def test_mutations_require_custom_header_and_remote_cookie_is_secure(self):
        response = await self.client.post('/api/operator-session', headers={'Authorization': f'Bearer {TOKEN}'})
        self.assertEqual(response.status_code, 403)
        await self.sign_in()
        self.assertEqual((await self.client.delete('/api/operator-session')).status_code, 403)
        self.assertTrue((await self.client.get('/api/operator-session')).json()['authenticated'])
        response = await self.client.post('/api/operator-session', headers={
            'X-LunchBox-Session': '1', 'Origin': 'https://pilot.example',
            'Host': 'pilot.example', 'Authorization': f'Bearer {TOKEN}',
        })
        self.assertIn('Secure', response.headers['set-cookie'])

    def test_bounded_store_does_not_evict_active_sessions(self):
        store = OperatorSessions(TOKEN, clock=lambda: self.now, lifetime=10, capacity=1)
        value, _ = store.create(None)
        with self.assertRaises(Exception) as error:
            store.create(None)
        self.assertEqual(error.exception.status_code, 503)
        self.assertIsNotNone(store.lookup(value))
        self.now += 10
        self.assertIsNone(store.lookup(value))
        store.create(None)
