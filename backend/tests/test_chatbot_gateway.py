"""Isolated failure tests: no model, external backend or database writes."""
import asyncio
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

import httpx
from fastapi import FastAPI, HTTPException

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from chatbot_gateway import ChatbotGateway, create_router


class GatewayTests(unittest.IsolatedAsyncioTestCase):
    async def test_forwarding_preserves_caller_credentials_and_evidence(self):
        requests = []

        def upstream(request):
            requests.append(request)
            if request.url.path == '/auth/session':
                return httpx.Response(401, json={'detail': 'Invalid staff token'}, headers={'WWW-Authenticate': 'Bearer'})
            return httpx.Response(200, json={'evidence': [{'source_kind': 'reference_document'}]},
                                  headers={'Set-Cookie': 'private=session', 'X-Internal': 'hidden'})

        app = FastAPI()
        app.include_router(create_router(ChatbotGateway(transport=httpx.MockTransport(upstream))))
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app), base_url='http://test') as client:
            response = await client.post('/chatbot/ask?language=en', json={'question': 'example'},
                                         headers={'Authorization': 'Bearer test-citizen', 'Cookie': 'storage=secret'})
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()['evidence'][0]['source_kind'], 'reference_document')
            self.assertNotIn('set-cookie', response.headers)
            self.assertNotIn('x-internal', response.headers)
            self.assertEqual(requests[0].headers['Authorization'], 'Bearer test-citizen')
            self.assertNotIn('cookie', requests[0].headers)
            self.assertEqual(requests[0].url.path, '/ask')
            self.assertEqual(requests[0].url.query, b'language=en')
            response = await client.get('/chatbot/auth/session', headers={'Authorization': 'Bearer test-staff'})
            self.assertEqual(response.status_code, 401)
            self.assertEqual(response.headers['www-authenticate'], 'Bearer')
            self.assertEqual(requests[1].headers['Authorization'], 'Bearer test-staff')
            await client.get('/chatbot/reports')
            self.assertNotIn('authorization', requests[-1].headers)
            for path in ['/chatbot/docs', '/chatbot/openapi.json', '/chatbot/unknown', '/chatbot/static/%252e%252e/private']:
                self.assertEqual((await client.get(path)).status_code, 404)

    async def test_circuit_opens_on_refusal_and_recovers(self):
        calls = 0
        available = False

        def upstream(request):
            nonlocal calls
            calls += 1
            if not available:
                raise httpx.ConnectError('private upstream URL must not escape', request=request)
            return httpx.Response(200, text='recovered')

        gateway = ChatbotGateway(transport=httpx.MockTransport(upstream))
        for _ in range(4):
            with self.assertRaises(HTTPException) as error:
                await gateway.exchange('GET', '/ui')
            self.assertEqual(error.exception.status_code, 503)
            self.assertNotIn('private upstream', error.exception.detail)
        self.assertEqual(calls, 3)
        self.assertEqual(gateway.active, 0)
        available = True
        gateway.open_until = time.monotonic() - 1
        self.assertEqual((await gateway.exchange('GET', '/ui')).body, b'recovered')
        self.assertEqual(gateway.failures, 0)
        self.assertEqual(gateway.open_until, 0)

    async def test_overload_and_timeout_leave_core_routes_responsive(self):
        started = asyncio.Event()

        async def slow(request):
            started.set()
            await asyncio.sleep(10)
            return httpx.Response(200)

        gateway = ChatbotGateway(transport=httpx.MockTransport(slow), timeout=0.15, capacity=1)
        app = FastAPI()
        app.include_router(create_router(gateway))

        @app.get('/core')
        async def core():
            return {'ok': True}

        async with httpx.AsyncClient(transport=httpx.ASGITransport(app), base_url='http://test') as client:
            pending = asyncio.create_task(client.get('/chatbot/ui'))
            await asyncio.wait_for(started.wait(), 1)
            self.assertEqual((await asyncio.wait_for(client.get('/core'), 0.1)).json(), {'ok': True})
            self.assertEqual((await client.get('/chatbot/ui')).status_code, 503)
            self.assertEqual((await pending).status_code, 503)
            self.assertEqual(gateway.active, 0)
            self.assertEqual((await client.get('/core')).status_code, 200)

    async def test_upstream_5xx_is_contained_and_does_not_leak_details(self):
        gateway = ChatbotGateway(transport=httpx.MockTransport(lambda request: httpx.Response(500, text='secret trace')))
        with self.assertRaises(HTTPException) as error:
            await gateway.exchange('POST', '/ask')
        self.assertEqual(error.exception.status_code, 503)
        self.assertNotIn('secret', error.exception.detail)

    async def test_real_http_upstream_and_request_body(self):
        received = []

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                received.append((self.path, self.headers.get('Authorization'),
                                 self.rfile.read(int(self.headers['Content-Length']))))
                self.send_response(200)
                self.send_header('Content-Type', 'application/json')
                self.end_headers()
                self.wfile.write(b'{"answer":"stub answer","evidence":[]}')

            def log_message(self, *args):
                pass

        server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            gateway = ChatbotGateway(f'http://127.0.0.1:{server.server_port}')
            app = FastAPI()
            app.include_router(create_router(gateway))
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app), base_url='http://test') as client:
                response = await client.post('/chatbot/ask?language=en', content=b'{"question":"example"}',
                                             headers={'Authorization': 'Bearer test-only'})
                self.assertEqual(response.json(), {'answer': 'stub answer', 'evidence': []})
                self.assertEqual(received, [('/ask?language=en', 'Bearer test-only', b'{"question":"example"}')])
        finally:
            await asyncio.to_thread(server.shutdown)
            server.server_close()
            thread.join()

    async def test_main_application_starts_and_core_routes_work_without_chatbot(self):
        # The actual app uses a temporary evidence root and a stub database factory.
        with tempfile.TemporaryDirectory() as evidence:
            with patch.dict(os.environ, {'EVIDENCE_ROOT': evidence, 'OPERATOR_TOKEN': 'x' * 32,
                                         'CHATBOT_BASE_URL': 'http://127.0.0.1:1'}):
                import app as storage

            class Database:
                def __enter__(self): return self
                def __exit__(self, *args): return False
                def execute(self, *args): return self
                def fetchone(self): return (1,)
                def fetchall(self): return []

            with patch.object(storage, 'connect', return_value=Database()):
                async with httpx.AsyncClient(transport=httpx.ASGITransport(storage.app), base_url='http://test') as client:
                    self.assertEqual((await client.get('/chatbot/status')).status_code, 503)
                    self.assertEqual((await client.get('/health')).status_code, 200)
                    response = await client.get('/sites', headers={'Authorization': 'Bearer ' + 'x' * 32})
                    self.assertEqual(response.status_code, 200)
                    self.assertEqual(response.json(), [])


if __name__ == '__main__':
    unittest.main()
