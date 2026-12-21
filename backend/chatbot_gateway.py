"""Optional Chatbot adapter. No database access, shared credential or startup probe."""
import asyncio
import os
import time
from urllib.parse import urlsplit

import httpx
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse, Response

MAX_BODY = 16 * 1024 * 1024
MAX_RESPONSE = 20 * 1024 * 1024
ROUTES = {'ui', 'dashboard', 'static', 'ask', 'auth', 'reports', 'hotspot-candidates',
          'operational', 'public', 'hotspots', 'health'}
REQUEST_HEADERS = {'authorization', 'x-reports-admin-token', 'content-type', 'accept'}
RESPONSE_HEADERS = {'content-type', 'www-authenticate', 'retry-after', 'content-disposition'}


class ChatbotGateway:
    def __init__(self, base_url=None, *, transport=None, timeout=65.0, capacity=4, cooldown=20.0):
        self.base_url = base_url or os.environ.get('CHATBOT_BASE_URL', 'http://127.0.0.1:8000')
        parsed = urlsplit(self.base_url)
        if (parsed.scheme not in {'http', 'https'} or not parsed.netloc or parsed.username
                or parsed.password or parsed.query or parsed.fragment or parsed.path not in {'', '/'}):
            raise ValueError('CHATBOT_BASE_URL must be an HTTP(S) origin without credentials')
        self.base_url = self.base_url.rstrip('/')
        self.transport = transport
        self.timeout = timeout
        self.capacity = capacity
        self.cooldown = cooldown
        self.active = 0
        self.failures = 0
        self.open_until = 0.0
        self.probing = False

    async def exchange(self, method, path, *, query='', headers=None, body=b''):
        # These counters are touched only on the ASGI event loop, with no await between
        # checking and reserving a slot. No wait queue can consume the main API's workers.
        if self.active >= self.capacity or time.monotonic() < self.open_until or self.probing:
            raise HTTPException(503, 'Chatbot temporarily unavailable', headers={'Retry-After': '20'})
        probe = self.open_until > 0
        if probe:
            self.probing = True
        self.active += 1
        failed = False
        try:
            limit = min(self.timeout, 4.0) if method == 'GET' and path in {'/ui', '/dashboard', '/health/live'} else self.timeout
            # Each request has isolated cookies/connections. Never reuse one staff caller's
            # session for another or inherit environment proxy settings. Redirects stay disabled.
            async with asyncio.timeout(limit):
                async with httpx.AsyncClient(transport=self.transport, trust_env=False,
                                            follow_redirects=False, timeout=httpx.Timeout(limit, connect=2.0)) as client:
                    url = self.base_url + path + (('?' + query) if query else '')
                    async with client.stream(method, url, headers=headers, content=body) as upstream:
                        chunks = []
                        total = 0
                        async for chunk in upstream.aiter_bytes():
                            total += len(chunk)
                            if total > MAX_RESPONSE:
                                raise HTTPException(502, 'Chatbot response exceeds the adapter limit')
                            chunks.append(chunk)
                        failed = upstream.status_code >= 500 or upstream.is_redirect
                        if failed:
                            raise HTTPException(503, 'Chatbot temporarily unavailable', headers={'Retry-After': '20'})
                        # Preserve caller-specific 401/403/404 and evidence/provenance bodies.
                        safe_headers = {key: value for key, value in upstream.headers.items() if key in RESPONSE_HEADERS}
                        safe_headers.update({'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff'})
                        return Response(b''.join(chunks), status_code=upstream.status_code, headers=safe_headers)
        except (httpx.HTTPError, TimeoutError):
            failed = True
            raise HTTPException(503, 'Chatbot temporarily unavailable', headers={'Retry-After': '20'}) from None
        finally:
            self.active -= 1
            self.probing = False
            if failed:
                self.failures += 1
                if self.failures >= 3 or probe:
                    self.open_until = time.monotonic() + self.cooldown
            elif not asyncio.current_task().cancelling() and (probe or not self.open_until):
                self.failures = 0
                self.open_until = 0.0


def create_router(gateway=None):
    gateway = gateway or ChatbotGateway()
    router = APIRouter(prefix='/chatbot', tags=['optional-chatbot'])

    @router.get('/status')
    async def status():
        response = await gateway.exchange('GET', '/health/live')
        if response.status_code != 200:
            raise HTTPException(503, 'Chatbot temporarily unavailable')
        return JSONResponse({'available': True}, headers={'Cache-Control': 'no-store'})

    @router.api_route('/{path:path}', methods=['GET', 'POST', 'PATCH', 'DELETE'])
    async def forward(path: str, request: Request):
        # Fixed origin and allowlisted paths; never offer arbitrary URL forwarding or
        # expose Chatbot docs/admin CLI. Authentication remains enforced by Chatbot.
        segments = path.split('/')
        if (segments[0] not in ROUTES or any(segment in {'.', '..'} for segment in segments)
                or '%' in path or '\\' in path or '//' in path):
            raise HTTPException(404, 'Unknown Chatbot route')
        body = bytearray()
        try:
            async with asyncio.timeout(10):
                async for chunk in request.stream():
                    body.extend(chunk)
                    if len(body) > MAX_BODY:
                        raise HTTPException(413, 'Chatbot upload exceeds the adapter limit')
        except TimeoutError:
            raise HTTPException(408, 'Chatbot upload timed out') from None
        headers = {key: value for key, value in request.headers.items() if key in REQUEST_HEADERS}
        return await gateway.exchange(request.method, '/' + path,
                                      query=request.url.query, headers=headers, body=bytes(body))

    return router
