/* global process, fetch */
import assert from 'node:assert/strict';
import { createServer as createHttpServer } from 'node:http';
import { once } from 'node:events';
import { test } from 'node:test';
import { createServer, preview } from 'vite';

async function upstream(service) {
  const server = createHttpServer(async (request, response) => {
    let body = '';
    for await (const chunk of request) body += chunk;
    response.setHeader('Content-Type', 'application/json');
    if (request.url === '/operator-session' && request.method === 'POST') {
      response.setHeader('Set-Cookie', 'lunchbox_session=routing-test; Path=/api; HttpOnly; SameSite=Strict');
    }
    response.end(JSON.stringify({ service, path: request.url, method: request.method,
      authorization: request.headers.authorization, cookie: request.headers.cookie, body }));
  });
  server.listen(0, '127.0.0.1');
  await once(server, 'listening');
  return { server, url: `http://127.0.0.1:${server.address().port}` };
}

// Real HTTP to the main backend boundary; its adapter is exercised by Python tests.
test('dev and preview support backend-adapter and local split routing', async t => {
  const storage = await upstream('storage');
  const chatbot = await upstream('chatbot');
  const previous = process.env.STORAGE_API_TARGET;
  const previousChatbot = process.env.CHATBOT_LOCAL_TARGET;
  process.env.STORAGE_API_TARGET = storage.url;
  try {
    for (const local of [false, true]) {
      process.env.CHATBOT_LOCAL_TARGET = local ? chatbot.url : '';
      const chatService = local ? 'chatbot' : 'storage';
      const chatPath = path => local ? path : `/chatbot${path}`;
      for (const mode of ['dev', 'preview']) {
        await t.test(`${mode}: ${local ? 'local' : 'backend'}`, async () => {
          // Vite dev treats port zero as 5173, which Windows may reserve.
          const options = { host: '127.0.0.1', strictPort: false };
          const vite = mode === 'dev'
            ? await createServer({ server: options })
            : await preview({ preview: { ...options, port: 0 } });
          try {
            if (mode === 'dev') await vite.listen();
            const url = `http://127.0.0.1:${vite.httpServer.address().port}`;
            const routes = [
              ['/api/health', 'storage', '/health'],
              ['/api/operator-session', 'storage', '/operator-session'],
              ['/api/lunchbox/observations?limit=100', 'storage', '/lunchbox/observations?limit=100'],
              ['/api/aerial/session', 'storage', '/aerial/session'],
              ['/api/chatbot/status', 'storage', '/chatbot/status'],
              ['/api/aerial/findings/example/previews/0', 'storage', '/aerial/findings/example/previews/0'],
              ...['/ui', '/ui?', '/ui?reload=1', '/dashboard?view=reports', '/static/app.js?v=refresh2', '/ask?trace=1',
                '/dashboard', '/static/app.js', '/ask', '/auth/login', '/reports', '/reports/1',
                '/hotspot-candidates', '/hotspot-candidates/1', '/operational/hotspot-candidates/gis',
                '/public/hotspots', '/hotspots', '/health', '/health/live', '/health/ready'].map(path => [path, chatService, chatPath(path)]),
            ];
            for (const [path, service, forwarded] of routes) {
              const response = await fetch(`${url}${path}`);
              assert.equal(response.status, 200, path);
              assert.deepEqual(await response.json(), { service, path: forwarded, method: 'GET', body: '' });
            }
            for (const [path, service, token] of [
              ['/api/aerial/cases', 'storage', 'test-storage-only'],
              ['/ask', chatService, 'test-chatbot-only'],
              ['/reports/1', chatService, 'test-staff-only'],
            ]) {
              const body = JSON.stringify({ example: service });
              const method = path === '/reports/1' ? 'PATCH' : 'POST';
              const response = await fetch(`${url}${path}`, { method, body,
                headers: { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' } });
              assert.deepEqual(await response.json(), { service, path: path.startsWith('/api/') ? path.slice(4) : chatPath(path),
                method, authorization: `Bearer ${token}`, body });
            }
            const session = await fetch(`${url}/api/operator-session`, { method: 'POST',
              headers: { Authorization: 'Bearer routing-test-token', 'X-LunchBox-Session': '1' } });
            assert.equal(session.headers.get('set-cookie'), 'lunchbox_session=routing-test; Path=/api; HttpOnly; SameSite=Strict');
            for (const [path, method] of [['/api/campuses', 'GET'], ['/api/operator-session', 'DELETE']]) {
              const response = await fetch(`${url}${path}`, { method,
                headers: { Cookie: 'lunchbox_session=routing-test', 'X-LunchBox-Session': '1' } });
              assert.deepEqual(await response.json(), { service: 'storage', path: path.slice(4), method,
                cookie: 'lunchbox_session=routing-test', body: '' });
            }
            // Prefix collisions must stay in the React app, including /assistant.
            for (const path of ['/assistant', '/staff-review', '/sites', '/lunchbox', '/reports-extra', '/apiary']) {
              const response = await fetch(`${url}${path}`);
              assert.match(response.headers.get('content-type'), /text\/html/, path);
              assert.match(await response.text(), /<div id="root">/, path);
            }
          } finally {
            if (mode === 'dev') await vite.close();
            else await new Promise(resolve => vite.httpServer.close(resolve));
          }
        });
      }
    }
  } finally {
    if (previous === undefined) delete process.env.STORAGE_API_TARGET;
    else process.env.STORAGE_API_TARGET = previous;
    if (previousChatbot === undefined) delete process.env.CHATBOT_LOCAL_TARGET;
    else process.env.CHATBOT_LOCAL_TARGET = previousChatbot;
    await new Promise(resolve => storage.server.close(resolve));
    await new Promise(resolve => chatbot.server.close(resolve));
  }
});
