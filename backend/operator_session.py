"""Bounded, process-local browser sessions for read-only LunchBox access."""
import hashlib
import secrets
import threading
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit

from fastapi import APIRouter, HTTPException, Request, Response

COOKIE = 'lunchbox_session'
COOKIE_PATH = '/api'
LIFETIME = 8 * 60 * 60
READ_ROUTES = {
    '/campuses', '/campuses/{campus_id}', '/lunchbox/devices',
    '/lunchbox/deployments', '/lunchbox/observations',
    '/lunchbox/observations/{observation_id}/image',
}


class OperatorSessions:
    def __init__(self, token, *, clock=time.monotonic, lifetime=LIFETIME, capacity=256):
        self.token = token
        self.clock = clock
        self.lifetime = lifetime
        self.capacity = capacity
        self.records = {}
        self.lock = threading.Lock()

    @staticmethod
    def digest(value):
        return hashlib.sha256(value.encode()).hexdigest()

    def prune(self):
        now = self.clock()
        for key, (deadline, _) in list(self.records.items()):
            if deadline <= now:
                del self.records[key]

    def lookup(self, value):
        with self.lock:
            self.prune()
            return self.records.get(self.digest(value or ''))

    def revoke(self, value):
        with self.lock:
            self.records.pop(self.digest(value or ''), None)

    def create(self, previous):
        with self.lock:
            self.prune()
            previous_key = self.digest(previous or '')
            if len(self.records) >= self.capacity and previous_key not in self.records:
                raise HTTPException(503, 'Browser session capacity reached. Try again later.')
            self.records.pop(previous_key, None)
            value = secrets.token_urlsafe(48)
            expires = (datetime.now(timezone.utc) + timedelta(seconds=self.lifetime)).isoformat()
            self.records[self.digest(value)] = (self.clock() + self.lifetime, expires)
            return value, expires

    def allows_read(self, request):
        route = request.scope.get('route')
        return (request.method == 'GET' and getattr(route, 'path', None) in READ_ROUTES
                and self.lookup(request.cookies.get(COOKIE)) is not None)

    @staticmethod
    def browser_request(request):
        # A cross-origin form cannot set this header. Do not enable credentialed CORS.
        if request.headers.get('X-LunchBox-Session') != '1':
            raise HTTPException(403, 'Same-origin browser session request required')

    @staticmethod
    def secure_cookie(request):
        # Only local HTTP development may omit Secure. Do not trust forwarded headers.
        origin = urlsplit(request.headers.get('origin', ''))
        loopback = {'localhost', '127.0.0.1', '::1'}
        return not (request.url.hostname in loopback and origin.hostname in loopback
                    and origin.scheme == 'http' and request.url.scheme == 'http')

    def router(self):
        router = APIRouter(prefix='/operator-session', tags=['LunchBox browser session'])

        @router.get('')
        def status(request: Request, response: Response):
            response.headers['Cache-Control'] = 'no-store'
            record = self.lookup(request.cookies.get(COOKIE))
            if record is None:
                return {'authenticated': False}
            return {'authenticated': True, 'expires_at': record[1]}

        @router.post('')
        def sign_in(request: Request, response: Response):
            self.browser_request(request)
            supplied = request.headers.get('authorization', '')
            scheme, _, credential = supplied.partition(' ')
            if scheme.lower() != 'bearer' or not secrets.compare_digest(credential.encode(), self.token.encode()):
                raise HTTPException(401, 'Valid operator token required', headers={'Cache-Control': 'no-store'})
            value, expires = self.create(request.cookies.get(COOKIE))
            response.set_cookie(COOKIE, value, path=COOKIE_PATH, httponly=True,
                                secure=self.secure_cookie(request), samesite='strict')
            response.headers['Cache-Control'] = 'no-store'
            return {'authenticated': True, 'expires_at': expires}

        @router.delete('')
        def sign_out(request: Request, response: Response):
            self.browser_request(request)
            self.revoke(request.cookies.get(COOKIE))
            response.delete_cookie(COOKIE, path=COOKIE_PATH, httponly=True,
                                   secure=self.secure_cookie(request), samesite='strict')
            response.headers['Cache-Control'] = 'no-store'
            return {'authenticated': False}

        return router
