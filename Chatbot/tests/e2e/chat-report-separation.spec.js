const { test, expect } = require('@playwright/test');
const ADMIN_HEADERS = { Authorization: 'Bearer arsha-e2e-admin-token' };
const PHOTO = Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=', 'base64');
const cases = [
 ['What can you do?', 'en', 'SYSTEM_INFO', 'ARSHA'],
 ['How do mosquitoes breed?', 'en', 'RAG', 'water'],
 ['Are there hotspots in Nashik?', 'en', 'STRUCTURED_SQL', 'synthetic'],
 ['I saw stagnant water near my home. Is that dangerous?', 'en', 'RAG', 'water'],
 ['What is dengue?', 'en', 'RAG', 'Dengue'],
 ['नाशिकमध्ये डासांची पैदास कशी थांबवायची?', 'mr', 'RAG', /पाणी|पाण्या/u],
 ['तू काय करू शकतोस?', 'mr', 'SYSTEM_INFO', 'ARSHA'],
 ['डेंगू से कैसे बचें?', 'hi', 'RAG', 'पानी'],
 ['नाशिक में मच्छरों के हॉटस्पॉट कहाँ हैं?', 'hi', 'STRUCTURED_SQL', 'demo'],
 ['Nashik मध्ये mosquito breeding कशी prevent करायची?', 'mr', 'RAG', /पाणी|पाण्या/u],
 ['मच्छरों से dengue prevention कैसे करें?', 'hi', 'RAG', 'पानी'],
];
async function openUi(page) {
 await page.route('https://**', r => r.abort());
 await page.route('**/health/ready', r => r.fulfill({json:{status:'ready'}}));
 await page.goto('/ui');
}
async function reportCount(request) {
 const r=await request.get('/reports', {headers:ADMIN_HEADERS});
 expect(r.status()).toBe(200); return (await r.json()).count;
}
async function ask(page, question) {
 await page.locator('#questionInput').fill(question);
 const reply=page.waitForResponse(r=>r.url().endsWith('/ask') && r.request().method()==='POST');
 await page.locator('#sendBtn').click();
 const response=await reply; expect(response.status()).toBe(200);
 await expect(page.locator('#sendBtn')).toBeEnabled();
 return await response.json();
}
test('ordinary multilingual chat never creates a report or success card', async ({page,request})=>{
 await openUi(page); const before=await reportCount(request); const posts=[];
 page.on('request',r=>{if(r.method()==='POST') posts.push(new URL(r.url()).pathname);});
 for (const [question,language,capability,fragment] of cases) {
  const data=await ask(page, question);
  expect(data.capability).toBe(capability); expect(data.metadata.language).toBe(language);
  if (fragment instanceof RegExp) expect(data.answer).toMatch(fragment);
  else expect(data.answer.toLowerCase()).toContain(fragment.toLowerCase());
  await expect(page.locator('.report-card')).toHaveCount(0);
 }
 expect(posts).toEqual(cases.map(()=>'/ask')); expect(await reportCount(request)).toBe(before);
 await expect(page.locator('.brand-name')).toHaveCSS('color','rgb(57, 255, 112)');
 await expect(page.locator('.brand-name')).toHaveCSS('font-weight','800');
 await page.screenshot({path:'test-results/arsha-chat-after.png',fullPage:true});
});
test('attachments and report-like text cannot authorize a report', async ({browser,request})=>{
 const context=await browser.newContext({permissions:['geolocation'], geolocation:{latitude:19.9975,longitude:73.7898}});
 const page=await context.newPage(); await openUi(page); const before=await reportCount(request); const posts=[];
 page.on('request',r=>{if(r.method()==='POST') posts.push(new URL(r.url()).pathname);});
 for (const kind of ['photo','gps','both']) {
  if(kind!=='gps') await page.locator('#photoInput').setInputFiles({name:'photo.png',mimeType:'image/png',buffer:PHOTO});
  if(kind!=='photo') {await page.locator('#gpsBtn').click();await expect(page.locator('#gpsPreviewCard')).toBeVisible();}
  await ask(page,'What can you do?'); await expect(page.locator('.report-card')).toHaveCount(0);
 }
 for(const text of ['Report: stagnant water','तक्रार: पाणी साचले','शिकायत: जलजमाव']) await ask(page,text);
 await page.locator('#photoInput').setInputFiles({name:'photo.png',mimeType:'image/png',buffer:PHOTO});
 await page.locator('#sendBtn').click();
 expect(posts).toEqual(Array(6).fill('/ask'));expect(await reportCount(request)).toBe(before);
 await expect(page.locator('.report-card')).toHaveCount(0);await context.close();
});
test('chat -> explicit report -> chat never inherits report state', async ({page,request})=>{
 await openUi(page);const before=await reportCount(request); const posts=[];
 page.on('request',r=>{if(r.method()==='POST') posts.push(new URL(r.url()).pathname);});
 await ask(page,'What can you do?');
 await page.locator('#sidebarToggleBtn').click();
 await page.getByRole('button',{name:'Report a breeding site',exact:true}).click();
 await expect(page.locator('#reportWorkflow')).toBeVisible();
 // Even while the report feature is open, Send still calls /ask.
 await ask(page,'How do mosquitoes breed?');
 await page.locator('#sidebarToggleBtn').click();
 await page.getByRole('button',{name:'Report a breeding site',exact:true}).click();
 await page.locator('#questionInput').fill('Stagnant water near the market drain');
 const pending=page.waitForResponse(r=>r.url().endsWith('/reports') && r.request().method()==='POST');
 await page.locator('#reportSubmitBtn').click(); const response=await pending;
 expect(response.status()).toBe(200);const receipt=await response.json();
 expect(receipt.status).toBe('pending_verification');
 await expect(page.locator('#sendBtn')).toBeEnabled();
 await expect(page.locator('.report-card')).toHaveCount(1);
 await expect(page.locator('.msg-row.assistant').filter({hasText:receipt.report_id})).toContainText('STATUS: PENDING VERIFICATION');
 await expect(page.locator('#reportWorkflow')).toBeHidden();
 await ask(page,'नाशिकमध्ये डासांची पैदास कशी थांबवायची?');
 await ask(page,'डेंगू से कैसे बचें?');
 expect(posts).toEqual(['/ask','/ask','/reports','/ask','/ask']);
 expect(await reportCount(request)).toBe(before+1);
 await expect(page.locator('.report-card')).toHaveCount(1);
});

test('chat waits through 35 seconds but aborts at the finite 60-second limit', async ({page})=>{
  await page.clock.install();
  await openUi(page);
  await page.route('**/ask', () => {});
  await page.locator('#questionInput').fill('What is the Breteau Index?');
  await page.locator('#sendBtn').click();
  await page.clock.fastForward(35_100);
  await expect(page.locator('#chatStream')).not.toContainText('Request timed out after 60 seconds.');
  await page.clock.fastForward(25_000);
  await expect(page.locator('#chatStream').getByText(/Request timed out after 60 seconds/)).toBeVisible();
});

test('D00 citizen history restores the demo label and Send works after reload', async ({page})=>{
  const errors = [];
  page.on('pageerror', error => errors.push(error.toString()));
  const posts = [];
  const first = 'List demo hotspots.';
  const second = 'What can ARSHA do?';
  const demo = 'Ward 5 is a synthetic hotspot.';
  const reply = 'ARSHA can explain mosquito prevention.';
  await page.route('**/ask', route => {
    const request = route.request();
    const question = request.postDataJSON().question;
    posts.push([request.method(), question]);
    return route.fulfill({json: {
      answer: question === first ? demo : reply,
      sources: [],
      metadata: question === first
        ? {route: 'structured', data_provenance: 'synthetic_demo_surveillance_database'}
        : {route: 'system'},
    }});
  });

  await openUi(page);
  await ask(page, first);
  const stream = page.locator('#chatStream');
  const label = stream.getByText('Demo data', {exact: true});
  await expect(stream.getByText(demo, {exact: true})).toBeVisible();
  await expect(label).toBeVisible();

  await page.reload();
  expect(errors).toEqual([]);
  await expect(stream.getByText(first, {exact: true})).toBeVisible();
  await expect(stream.getByText(demo, {exact: true})).toBeVisible();
  await expect(label).toBeVisible();

  await ask(page, second);
  await expect(stream.getByText(reply, {exact: true})).toBeVisible();
  expect(posts).toEqual([['POST', first], ['POST', second]]);
  await expect(page.locator('#questionInput')).toBeEditable();
  await expect(page.locator('#sendBtn')).toBeEnabled();
  expect(errors).toEqual([]);
});

test('D02 unusable chat successes show a safe retry and never enter history', async ({page}) => {
  const invalid = [
    {json: {}},
    {json: {answer: ''}},
    {json: {answer: '  \n\t'}},
    {json: {answer: '[Chunk 1]', conversation_id: 'discarded', metadata: {
      data_provenance: 'synthetic_demo_surveillance_database',
    }}},
    {json: {answer: '** **'}},
    {json: {answer: {text: 'unexpected'}}},
    {json: []},
    {contentType: 'application/json', body: 'null'},
    {contentType: 'application/json', body: '{"answer":"unexpected"'},
    {contentType: 'text/html', body: '<html>unexpected</html>'},
    {contentType: 'text/plain', body: '{"answer":"unexpected"}'},
    {status: 204, body: ''},
  ];
  const posts = [];
  const errors = [];
  page.on('pageerror', error => errors.push(error.name));
  await page.route('**/ask', route => {
    posts.push(route.request().postDataJSON());
    return route.fulfill(invalid[posts.length - 1] || {
      contentType: 'application/json; charset=utf-8',
      json: {answer: 'उत्तर उपलब्ध आहे.', sources: [], metadata: {language: 'mr'}},
    });
  });
  await openUi(page);
  const stream = page.locator('#chatStream');
  const input = page.locator('#questionInput');
  const send = page.locator('#sendBtn');
  const savedReplies = () => page.evaluate(() =>
    JSON.parse(localStorage.getItem('mosquito_rag_conversations_v1'))[0].messages
      .filter(message => message.role === 'assistant').length);
  for (let i = 0; i < invalid.length; i++) {
    await input.fill('Synthetic question ' + i);
    await send.click();
    await expect(send).toBeEnabled();
    await expect(input).toBeEditable();
    await expect(stream.locator('.typing-indicator')).toHaveCount(0);
    const last = stream.locator('.msg-row.assistant').last();
    await expect(last.getByRole('button', {name: 'Retry query'})).toBeVisible({timeout: 2000});
    await expect(last).toContainText('No usable answer');
    await expect(last).not.toContainText(/unexpected|Network connection|Demo data/i);
    expect(await savedReplies()).toBe(0);
    expect(posts).toHaveLength(i + 1);
  }
  await stream.getByRole('button', {name: 'Retry query'}).last().click();
  await expect(stream.getByText('उत्तर उपलब्ध आहे.', {exact: true})).toBeVisible();
  expect(posts).toHaveLength(invalid.length + 1);
  expect(posts.at(-1).question).toBe(posts.at(-2).question);
  expect(posts.every(body => !body.conversation_id)).toBe(true);
  expect(await savedReplies()).toBe(1);
  await page.reload();
  await expect(stream.locator('.msg-row.assistant')).toHaveCount(1);
  await expect(stream.getByText('उत्तर उपलब्ध आहे.', {exact: true})).toBeVisible();
  expect(errors).toEqual([]);
});

// A fulfilled Playwright route cannot hold the body open after sending headers.
// Serve the real UI and a partial JSON response on the same loopback origin.
async function withStalledBody(page, endpoint, status, run, entry = '/ui', interrupt = false) {
  const http = require('node:http');
  const fs = require('node:fs');
  const assets = {
    '/dashboard': ['dashboard.html', 'text/html'],
    '/ui': ['index.html', 'text/html'],
    '/static/app.js': ['app.js', 'application/javascript'],
    '/static/style.css': ['style.css', 'text/css'],
  };
  const calls = [];
  const server = http.createServer((req, res) => {
    const path = req.url.split('?')[0];
    req.resume();
    if (Object.hasOwn(assets, path)) {
      const [file, type] = assets[path];
      res.setHeader('Content-Type', type + '; charset=utf-8');
      return res.end(fs.readFileSync('static/' + file));
    }
    res.setHeader('Content-Type', 'application/json');
    if (path === endpoint || req.method === "POST") {
      calls.push(path);
      if (path === endpoint && calls.length === 1) {
        if (status !== null) {
          res.writeHead(status);
          res.flushHeaders();
          res.write('{');
          if (interrupt) setTimeout(() => res.destroy(), 50);
        }
        return;
      }
    }
    if (path === '/health/ready') return res.end('{"status":"ready"}');
    if (path === '/auth/session') return res.end('{"authenticated":true,"role":"admin","user_id":"fixture"}');
    if (path === '/reports' && req.method === 'GET') return res.end('{"reports":[],"count":0}');
    if (req.method !== 'POST') return res.writeHead(404).end();
    res.end(JSON.stringify({answer: 'Recovered reply', sources: [], metadata: {}}));
  });
  await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
  try {
    await page.route('https://**', route => route.abort());
    await page.clock.install();
    await page.goto('http://127.0.0.1:' + server.address().port + entry);
    await run(calls);
  } finally {
    server.close();
    server.closeAllConnections();
  }
}

for (const endpoint of ['/ask', '/reports']) {
  for (const status of [200, 503]) {
    test(`D01 stalled ${endpoint} body after HTTP ${status} headers`, async ({page}) => {
      await withStalledBody(page, endpoint, status, async posts => {
        const report = endpoint === '/reports';
        const deadline = report ? 35000 : 60000;
        const input = page.locator('#questionInput');
        const send = page.locator('#sendBtn');
        const stream = page.locator('#chatStream');
        if (report) {
          await page.locator('#sidebarToggleBtn').click();
          await page.getByRole('button', {name: 'Report a breeding site', exact: true}).click();
        }
        await input.fill('Synthetic timeout check');
        const headers = page.waitForResponse(r => r.url().endsWith(endpoint) && r.request().method() === 'POST');
        await (report ? page.locator('#reportSubmitBtn') : send).click();
        expect((await headers).status()).toBe(status);
        await page.clock.fastForward(deadline - 5000);
        await expect(input).toBeDisabled();
        await expect(send).toBeDisabled();
        await expect(stream.locator('.typing-indicator')).toBeVisible();
        await page.clock.fastForward(6000);
        await expect(input).toBeEditable({timeout: 3000});
        await expect(send).toBeEnabled();
        await expect(stream.locator('.typing-indicator')).toHaveCount(0);
        if (report) {
          await expect(stream.getByText(/timed out after 35 seconds.*may have been saved/i)).toBeVisible();
          await expect(stream.getByText('Retry query')).toHaveCount(0);
          await expect(page.locator('#reportSubmitBtn')).toBeEnabled();
        } else {
          await expect(stream.getByText(/Request timed out after 60 seconds/)).toBeVisible();
        }
        await ask(page, 'Can I ask again?');
        await expect(stream.getByText('Recovered reply')).toBeVisible();
        await page.clock.fastForward(61000);
        expect(posts).toEqual([endpoint, '/ask']);
        await expect(input).toBeEditable();
        await expect(send).toBeEnabled();
      });
    });
  }
}

test('D01 a superseded deadline cannot abort or reset the next chat', async ({page}) => {
  await withStalledBody(page, '/ask', 200, async () => {
    const input = page.locator('#questionInput');
    const send = page.locator('#sendBtn');
    const headers = page.waitForResponse('**/ask');
    await input.fill('First request');
    await send.click();
    await headers;
    await page.clock.fastForward(15000);

    // Saving the current citizen role resets the active request and conversation.
    await page.locator('#roleSwitchBtn').click();
    await page.locator('#saveRoleBtn').click();
    await expect(send).toBeEnabled();
    let release;
    const gate = new Promise(resolve => { release = resolve; });
    await page.route('**/ask', async route => {
      await gate;
      await route.fulfill({json: {answer: 'Second reply', sources: [], metadata: {}}});
    });
    const next = page.waitForRequest('**/ask');
    await input.fill('Second request');
    await send.click();
    await next;
    try {
      await page.clock.fastForward(46000);
      await expect(input).toBeDisabled();
      await expect(send).toBeDisabled();
      await expect(page.locator('.typing-indicator')).toBeVisible();
    } finally {
      release();
    }
    await expect(page.getByText('Second reply', {exact: true})).toBeVisible();
    await expect(page.getByText(/timed out after/i)).toHaveCount(0);
    await expect(input).toBeEditable();
    await expect(send).toBeEnabled();
  });
});

async function chooseChat(page, title) {
  await page.locator('#sidebarToggleBtn').click();
  await page.locator('.conv-title').filter({hasText: title}).click();
}

// Hold the first reply until navigation is complete, without wall-clock sleeps.
async function delayedChat(page, outcome, navigate) {
  const bodies = [];
  let release;
  const gate = new Promise(resolve => { release = resolve; });
  await page.route('**/ask', async route => {
    bodies.push(route.request().postDataJSON());
    if (bodies.length === 1) {
      await gate;
      if (outcome === 'network') return route.abort('connectionreset');
      if (outcome === 'http') return route.fulfill({status: 503, json: {detail: 'Delayed error'}});
      if (outcome === 'invalid') return route.fulfill({json: {}});
      return route.fulfill({json: {
        answer: 'Delayed synthetic reply', sources: [], conversation_id: 'origin-only',
        metadata: {route: 'structured', data_provenance: 'synthetic_demo_surveillance_database'},
      }});
    }
    return route.fulfill({json: {answer: 'Next reply', sources: [], metadata: {}}});
  });
  await openUi(page);
  await page.locator('#questionInput').fill('Origin chat');
  await page.locator('#sendBtn').click();
  try {
    await expect.poll(() => bodies.length).toBe(1);
    await navigate();
  } finally {
    release();
  }
  await expect(page.locator('#sendBtn')).toBeEnabled();
  await expect(page.locator('#questionInput')).toBeEditable();
  return bodies;
}

async function newChat(page) {
  await page.locator('#sidebarToggleBtn').click();
  await page.locator('#newChatBtn').click();
}

const demoReceipt = {report_id: 'rpt_test_origin', status: 'pending_verification', ai_visual_assessment: 'Synthetic assessment'};
async function openReport(page) {
  await page.locator('#sidebarToggleBtn').click();
  await page.getByRole('button', {name: 'Report a breeding site', exact: true}).click();
}

for (const outcome of ['receipt', 'network', 'invalid', '503']) {
  test(`D05 delayed report ${outcome} stays with its origin`, async ({page}) => {
    const posts = [];
    let release;
    const gate = new Promise(resolve => { release = resolve; });
    page.on('request', r => { if (r.method() === 'POST') posts.push(new URL(r.url()).pathname); });
    const retryKeys = [];
    await page.route('**/reports', async route => {
      const key = route.request().headers()['idempotency-key'];
      expect(key).toMatch(/^[0-9a-f-]{36}$/);
      expect(route.request().postDataBuffer().toString()).toContain('name="idempotency_key"\r\n\r\n' + key);
      retryKeys.push(key);
      expect(key).toBe(retryKeys[0]);
      if (posts.length === 1) {
        await gate;
        if (outcome === 'network') return route.abort('connectionreset');
        if (outcome === 'invalid') return route.fulfill({json: {}});
        if (outcome === '503') return route.fulfill({status: 503, json: {detail: 'Unavailable'}});
      }
      return route.fulfill({json: demoReceipt});
    });
    await openUi(page);
    await openReport(page);
    const input = page.locator('#questionInput');
    await input.fill('Origin report');
    await page.locator('#reportSubmitBtn').click();
    try {
      await expect.poll(() => posts.length).toBe(1);
      for (const selector of ['#clearBtn', '#clearHistoryBtn', '.conv-item.active .conv-del-btn']) {
        await expect(page.locator(selector)).toBeDisabled();
      }
      await newChat(page);
    } finally { release(); }
    await expect(page.locator('#sendBtn')).toBeEnabled();
    await expect(page.locator('#clearBtn')).toBeEnabled();
    expect(await page.locator('#chatStream .msg-row.assistant').count()).toBe(0);
    await chooseChat(page, 'Origin report');
    const review = page.getByRole('button', {name: 'Review report'});
    if (outcome !== 'receipt') {
      await expect(page.locator('#chatStream').getByText(/may have been saved/i)).toBeVisible();
      await expect(page.getByText('Retry query')).toHaveCount(0);
      await expect(page.locator('.report-card')).toHaveCount(0);
      await expect(review).toBeDisabled();
      await page.getByRole('checkbox', {name: /checked with staff/i}).check();
      await review.click();
      await expect(input).toHaveValue('Origin report');
      await expect(page.locator('#reportWorkflow')).toBeVisible();
      expect(posts).toEqual(['/reports']);
      await page.locator('#reportSubmitBtn').click();
    }
    await expect(page.locator('#chatStream').getByText(demoReceipt.report_id, {exact:true})).toBeVisible();
    await expect(review).toHaveCount(0);
    await page.reload();
    await expect(page.locator('.report-card')).toHaveCount(0);
    await chooseChat(page, 'Origin report');
    await expect(page.locator('#chatStream').getByText(demoReceipt.report_id, {exact:true})).toBeVisible();
    expect(posts).toEqual(outcome === 'receipt' ? ['/reports'] : ['/reports', '/reports']);
  });
}

test('D05 photo-only rejection offers explicit report review without chat retry', async ({page}) => {
  const posts = [];
  page.on('request', r => { if (r.method() === 'POST') posts.push(new URL(r.url()).pathname); });
  await page.route('**/reports', route => posts.length === 1
    ? route.fulfill({status: 422, json: {detail: []}})
    : route.fulfill({json: demoReceipt}));
  await openUi(page);
  await openReport(page);
  const attach = () => page.locator('#photoInput').setInputFiles({name:'test.png', mimeType:'image/png', buffer:PHOTO});
  await attach();
  await page.locator('#reportSubmitBtn').click();
  await expect(page.locator('#sendBtn')).toBeEnabled();
  expect(await page.getByText('Retry query').count()).toBe(0);
  await expect(page.locator('#chatStream').getByText(/reattach your photo/i)).toBeVisible();
  await page.getByRole('button', {name:'Review report'}).click();
  await expect(page.locator('#reportWorkflow')).toBeVisible();
  await expect(page.locator('#questionInput')).toHaveValue('');
  await attach();
  expect(posts).toEqual(['/reports']);
  await page.locator('#reportSubmitBtn').click();
  await expect(page.locator('#chatStream').getByText(demoReceipt.report_id, {exact:true})).toBeVisible();
  expect(posts).toEqual(['/reports','/reports']);
});

test('D04 delayed answer and follow-up context belong to the original chat', async ({page}) => {
  const bodies = await delayedChat(page, 'success', () => newChat(page));
  const stream = page.locator('#chatStream');
  await expect(stream.locator('.msg-row')).toHaveCount(0);
  await ask(page, 'Other chat');
  expect(bodies[1].conversation_id).toBeUndefined();
  await chooseChat(page, 'Origin chat');
  await expect(stream.getByText('Delayed synthetic reply', {exact: true})).toBeVisible({timeout: 2000});
  await expect(stream.getByText('Demo data', {exact: true})).toBeVisible();
  await expect(stream.getByText('Next reply')).toHaveCount(0);
  await ask(page, 'Original follow-up');
  expect(bodies[2].conversation_id).toBe('origin-only');
  await page.reload();
  await chooseChat(page, 'Origin chat');
  await expect(stream.getByText('Delayed synthetic reply', {exact: true})).toHaveCount(1);
  const saved = await page.evaluate(() => localStorage.getItem('mosquito_rag_conversations_v1'));
  expect(saved).not.toContain('origin-only');
});

for (const outcome of ['http', 'network', 'invalid']) {
  test(`D04 ${outcome} failure and retry stay in the original chat`, async ({page}) => {
    const bodies = await delayedChat(page, outcome, () => newChat(page));
    const stream = page.locator('#chatStream');
    await expect(stream.locator('.msg-row')).toHaveCount(0);
    await chooseChat(page, 'Origin chat');
    await expect(stream).toContainText('Unable to process query');
    await stream.getByRole('button', {name: 'Retry query'}).click();
    await expect(stream.getByText('Next reply')).toBeVisible();
    expect(bodies.map(body => body.question)).toEqual(['Origin chat', 'Origin chat']);
  });
}

test('D04 deleted chat is never restored by a late reply', async ({page}) => {
  await delayedChat(page, 'success', async () => {
    await page.locator('#sidebarToggleBtn').click();
    await page.getByRole('button', {name: 'Delete chat: Origin chat'}).click();
    await expect(page.locator('#sendBtn')).toBeEnabled();
  });
  await expect(page.locator('#chatStream .msg-row')).toHaveCount(0);
  await page.reload();
  await expect(page.locator('.conv-title')).toHaveText('New Conversation');
  await expect(page.locator('#chatStream .msg-row')).toHaveCount(0);
});

test('D04 returning before completion restores the pending indicator exactly once', async ({page}) => {
  const stream = page.locator('#chatStream');
  await delayedChat(page, 'success', async () => {
    await newChat(page);
    await expect(stream.locator('.typing-indicator')).toHaveCount(0);
    await chooseChat(page, 'Origin chat');
    await expect(stream.locator('.typing-indicator')).toBeVisible();
  });
  await expect(stream.locator('.typing-indicator')).toHaveCount(0);
  await expect(stream.getByText('Delayed synthetic reply', {exact: true})).toHaveCount(1);
});

test('D04 timeout while viewing another chat only appears in the original', async ({page}) => {
  await withStalledBody(page, '/ask', 200, async posts => {
    const headers = page.waitForResponse('**/ask');
    await page.locator('#questionInput').fill('Origin chat');
    await page.locator('#sendBtn').click();
    await headers;
    await newChat(page);
    await page.clock.fastForward(61000);
    await expect(page.locator('#sendBtn')).toBeEnabled();
    await expect(page.locator('#chatStream .msg-row')).toHaveCount(0);
    await chooseChat(page, 'Origin chat');
    await expect(page.locator('#chatStream').getByText(/Request timed out after 60 seconds/)).toBeVisible();
    expect(posts).toEqual(['/ask']);
  });
});

test('D04 expired staff access cannot move a retry into citizen chat', async ({page}) => {
  await openUi(page);
  await page.route('**/auth/session', route => route.fulfill({json: {authenticated: true, role: 'admin'}}));
  await page.locator('#roleSwitchBtn').click();
  await page.locator('input[name="userRoleChoice"][value="administrator"]').check();
  await page.locator('#staffTokenInput').fill('arsha-e2e-admin-token');
  await page.locator('#saveRoleBtn').click();
  await expect(page.locator('#currentRoleBadge')).toContainText('Administrator');
  await page.route('**/ask', route => route.fulfill({status: 401, json: {detail: 'STAFF_ONLY_ERROR'}}));
  await page.locator('#questionInput').fill('STAFF_ONLY_QUESTION');
  await page.locator('#sendBtn').click();
  await expect(page.locator('#currentRoleBadge')).toContainText('Citizen');
  await expect(page.locator('#chatStream')).not.toContainText('STAFF_ONLY');
  await expect(page.getByRole('button', {name: 'Retry query'})).toHaveCount(0);
  expect(await page.evaluate(() => localStorage.getItem('mosquito_rag_conversations_v1'))).not.toContain('STAFF_ONLY');
});

test('browser reuses only the active server conversation id and starts fresh on new chat', async ({page})=>{
 await openUi(page);
 const bodies=[];
 await page.route('**/ask', async route=>{
  bodies.push(route.request().postDataJSON());
  await route.fulfill({json:{answer:'Safe public answer',sources:[],metadata:{route:'rag',language:'en'},
    capability:'RAG',evidence:[],conversation_id:bodies.length<3?'server-public-1':'server-public-2',
    conversation_reset:false,context_used:bodies.length===2}});
 });
 await ask(page,'What does NMC do for mosquito control?');
 await ask(page,'Does that include fogging?');
 expect(bodies[0].conversation_id).toBeUndefined();
 expect(bodies[1].conversation_id).toBe('server-public-1');
 await page.locator('#sidebarToggleBtn').click();
 await page.locator('#newChatBtn').click();
 await ask(page,'What is dengue?');
 expect(bodies[2].conversation_id).toBeUndefined();
 const stored=await page.evaluate(()=>localStorage.getItem('mosquito_rag_conversations_v1'));
 expect(stored).not.toContain('server-public-1');
});

test('staff server conversation id is discarded on role transition', async ({page})=>{
 await openUi(page);
 await page.route('**/auth/session',route=>route.fulfill({json:{access_mode:'staff',authenticated:true,
  role:'admin',user_id:'e2e_admin',permissions:[]}}));
 const bodies=[];
 await page.route('**/ask',async route=>{
  bodies.push(route.request().postDataJSON());
  await route.fulfill({json:{answer:bodies.length===1?'PROTECTED_STAFF_ANSWER':'Public answer',sources:[],
    metadata:{route:'rag',language:'en'},capability:'RAG',evidence:[],
    conversation_id:bodies.length===1?'server-staff-1':'server-public-1',
    conversation_reset:false,context_used:false}});
 });
 await page.locator('#roleSwitchBtn').click();
 await page.locator('input[name="userRoleChoice"][value="administrator"]').check();
 await page.locator('#staffTokenInput').fill('arsha-e2e-admin-token');
 await page.locator('#saveRoleBtn').click();
 await expect(page.locator('#currentRoleBadge')).toContainText('Administrator');
 await ask(page,'What does NMC do for mosquito control?');
 await page.locator('#roleSwitchBtn').click();
 await page.locator('input[name="userRoleChoice"][value="citizen"]').check();
 await page.locator('#saveRoleBtn').click();
 await expect(page.locator('#currentRoleBadge')).toContainText('Citizen');
 await ask(page,'Does that include fogging?');
 expect(bodies[1].conversation_id).toBeUndefined();
 await expect(page.getByText('PROTECTED_STAFF_ANSWER')).toHaveCount(0);
 const stored=await page.evaluate(()=>localStorage.getItem('mosquito_rag_conversations_v1'));
 expect(stored).not.toContain('server-staff-1');
 expect(stored).not.toContain('PROTECTED_STAFF_ANSWER');
});

for (const mode of ['blocked storage', 'blocked session', 'invalid report', 'quota exceeded']) {
  test('Startup recovery with ' + mode, async ({page}) => {
    const errors = [];
    page.on('pageerror', error => errors.push(error.message));
    await page.addInitScript(mode => {
      const deny = () => { throw new DOMException('Storage denied', 'SecurityError'); };
      if (mode === 'blocked storage') {
        Object.defineProperty(window, 'localStorage', {get: deny});
        Object.defineProperty(window, 'sessionStorage', {get: deny});
        return;
      }
      if (mode === 'blocked session') {
        localStorage.setItem('mosquito_rag_role', 'administrator');
        Object.defineProperty(window, 'sessionStorage', {get: deny});
      }
      localStorage.setItem('mosquito_rag_conversations_v1', JSON.stringify([{
        id: 'saved', access_mode: 'citizen', messages: [
          {role: 'assistant', data: {answer: 'Saved response'}},
          ...(mode === 'invalid report' ? [
            {role: 'report', report: {report_id: 'broken', status: 42}}, null,
          ] : []),
          {role: 'report', report: {report_id: 'good_receipt', status: 'pending_verification'}},
        ],
      }]));
      if (mode === 'quota exceeded') Storage.prototype.setItem = () => {
        throw new DOMException('Storage full', 'QuotaExceededError');
      };
    }, mode);
    await page.route('**/ask', route => route.fulfill({json: {
      answer: 'Reply to ' + route.request().postDataJSON().question,
    }}));
    await openUi(page);
    await page.reload();
    const stream = page.locator('#chatStream');
    if (mode !== 'blocked storage') {
      await expect(stream).toContainText('Saved response');
      await expect(stream).toContainText('good_receipt');
      await expect(stream).not.toContainText('broken');
    }
    await ask(page, 'first question');
    await expect(stream).toContainText('Reply to first question');
    await page.locator('#questionInput').fill('second question');
    await page.locator('#questionInput').press('Enter');
    await expect(stream).toContainText('Reply to second question');
    expect(errors).toEqual([]);
  });
}

for (const status of [429, 503]) {
  test('Capacity retry hint for HTTP ' + status, async ({page}) => {
    let calls = 0;
    await page.route('**/ask', route => {
      calls++;
      if (calls === 1) return route.fulfill({
        status, headers: {'Retry-After': '7'},
        json: status === 429 ? {detail: 'Rate limited.'} : {answer: 'Chat is busy.'},
      });
      return route.fulfill({json: {answer: 'Recovered'}});
    });
    await openUi(page);
    await page.locator('#questionInput').fill('Hello');
    await page.locator('#sendBtn').click();
    await expect(page.locator('#chatStream')).toContainText('Try again in 7 seconds.');
    expect(calls).toBe(1);
    await page.getByRole('button', {name: 'Retry query'}).click();
    await expect(page.locator('#chatStream')).toContainText('Recovered');
    expect(calls).toBe(2);
  });
}

for (const [stall, status] of [['headers', null], ['body', 200]]) {
  test('D16 health deadline, no overlapping polls and recovery at ' + stall, async ({page}) => {
    await withStalledBody(page, '/health/ready', status, async calls => {
      await expect.poll(() => calls.length).toBe(1);
      await page.clock.fastForward(5500);
      await expect(page.locator('#statusIndicator')).toContainText('Health check timed out');
      await expect(page.locator('#questionInput')).toBeEditable();
      // The old fixed interval would have dispatched again by 16 seconds.
      await page.clock.fastForward(10500);
      expect(calls).toHaveLength(1);
      await page.clock.fastForward(5000);
      await expect(page.locator('#statusIndicator')).toContainText('Ready');
      expect(calls).toHaveLength(2);
    });
  });

  for (const entry of ['/ui', '/dashboard']) {
    test('D16 session deadline and retry on ' + entry + ' at ' + stall, async ({page}) => {
      await withStalledBody(page, '/auth/session', status, async calls => {
        const chat = entry === '/ui';
        if (chat) {
          await page.locator('#roleSwitchBtn').click();
          await page.locator('input[name="userRoleChoice"][value="administrator"]').check();
        }
        const token = page.locator('#staffTokenInput');
        const submit = page.locator(chat ? '#saveRoleBtn' : '#authBtn');
        await token.fill('test-fixture');
        await submit.click();
        await expect.poll(() => calls.length).toBe(1);
        await page.clock.fastForward(8000);
        await expect(submit).toBeDisabled();
        await page.clock.fastForward(2500);
        await expect(submit).toBeEnabled();
        await expect(token).toBeEditable();
        if (chat) {
          await expect(token).toHaveJSProperty('validationMessage', 'Staff verification timed out. Please try again.');
          await expect(page.locator('#currentRoleBadge')).toContainText('Citizen');
        } else {
          await expect(page.locator('#authStatusText')).toContainText('timed out');
          await expect(page.locator('#logoutBtn')).toBeHidden();
        }
        await submit.click();
        await expect(page.locator(chat ? '#currentRoleBadge' : '#authStatusText'))
          .toContainText(chat ? 'Administrator' : 'Access mode: STAFF');
        expect(calls).toHaveLength(2);
      }, entry);
    });
  }
}

test('D16 closing the role dialog cancels pending verification', async ({page}) => {
  await withStalledBody(page, '/auth/session', 200, async calls => {
    await page.locator('#roleSwitchBtn').click();
    await page.locator('input[name="userRoleChoice"][value="administrator"]').check();
    await page.locator('#staffTokenInput').fill('old-fixture');
    await page.locator('#saveRoleBtn').click();
    await expect.poll(() => calls.length).toBe(1);
    await page.locator('#closeRoleModalBtn').click();
    await page.clock.fastForward(11000);
    await expect(page.locator('#currentRoleBadge')).toContainText('Citizen');
    await page.locator('#roleSwitchBtn').click();
    await expect(page.locator('#saveRoleBtn')).toBeEnabled();
    await expect(page.locator('#staffTokenInput')).toHaveJSProperty('validationMessage', '');
  });
});

test('Clear resets saved turns and the next request context', async ({page}) => {
  const bodies = [];
  await page.route('**/ask', route => {
    bodies.push(route.request().postDataJSON());
    return route.fulfill({json: {answer: 'Test reply', conversation_id: 'first-context'}});
  });
  await openUi(page);
  await ask(page, 'Previous subject');
  await ask(page, 'Follow up');
  expect(bodies[1].conversation_id).toBe('first-context');
  await page.locator('#clearBtn').click();
  await expect(page.locator('#chatStream .msg-row')).toHaveCount(0);
  await ask(page, 'New subject');
  expect(bodies[2].conversation_id).toBeUndefined();
  await page.reload();
  await expect(page.locator('#chatStream')).toContainText('New subject');
  await expect(page.locator('#chatStream')).not.toContainText('Previous subject');
});

test('D07 counts Unicode code points and retains invalid drafts', async ({page}) => {
  await openUi(page);
  const input = page.locator('#questionInput');
  const posts = [];
  page.on('request', r => { if (r.url().endsWith('/ask')) posts.push(r.postDataJSON().question); });
  for (const [text, message] of [['  ', 'Enter a question'], ['क्या है ' + 'x'.repeat(4001), '4000 अक्षरों'],
      ['काय आहे ' + '😀'.repeat(4001), '4000 अक्षरां'], ['😀'.repeat(4001), '4000 characters']]) {
    await input.fill(text);
    await input.press('Enter');
    await expect(page.locator('#chatStream')).toContainText(message);
    await expect(input).toHaveValue(text);
  }
  expect(posts).toEqual([]);
  const question = 'a\n' + '😀'.repeat(3998);
  await ask(page, question);
  expect(posts).toEqual([question]);
  const invalid = await page.request.post('/ask', {data:{question:question+'x'}});
  expect(invalid.status()).toBe(422);
});

test('D07 rejects unsafe bodies and distinguishes correction from retry', async ({page}) => {
  await openUi(page);
  const stream = page.locator('#chatStream');
  const input = page.locator('#questionInput');
  const cases = [
    [422, '{"detail":[{"msg":"SECRET"},{"msg":"SECRET"}]}', 'en', 'edit it'],
    [422, '{"detail":{"msg":"SECRET"}}', 'hi', 'प्रश्न जाँचें'],
    [422, '{"detail":"SECRET"}', 'mr', 'प्रश्न तपासून'],
    [400, 'null', 'en', 'edit it'], [401, '{}', 'en', 'staff token'],
    [403, '', 'hi', 'अनुमति'], [409, '{}', 'en', 'conflicts'],
    [404, '<html>SECRET', 'mr', 'तात्पुरती'], [500, '', 'en', 'temporarily'],
    [502, '<html>SECRET', 'hi', 'अस्थायी'], [504, '{', 'mr', 'वेळेत'],
    [503, '{"metadata":{"error_type":"llm_unavailable"}}', 'hi', 'भाषा मॉडल'],
    [503, '{"metadata":{"error_type":"pipeline_not_ready"}}', 'mr', 'सुरू होत'],
    [503, '{"metadata":{"error_type":"inference_busy"}}', 'en', 'busy'],
    [0, '', 'mr', 'जोडणी'],
  ];
  for (const [status, body, language, message] of cases) {
    await page.selectOption('#langSelect', language);
    await page.route('**/ask', route => status ? route.fulfill({status, body, contentType:'application/json'}) : route.abort(), {times:1});
    await input.fill('Question');
    await input.press('Enter');
    const last = stream.locator('.msg-row.assistant').last();
    await expect(last).toContainText(message);
    await expect(last.locator('button')).toHaveCount(!status || status >= 500 ? 1 : 0);
    await expect(input).toBeEditable();
    await expect(page.locator('#langSelect')).toBeEnabled();
    await expect(stream).not.toContainText(/SECRET|\[object Object\]|undefined|null|NaN/);
  }
  await ask(page,'Hello');
  await expect(stream.locator('.formatted-answer').last()).toBeVisible();
});

test('D07 rejected report review never posts a chat on Enter', async ({page}) => {
  await openUi(page);
  await openReport(page);
  const posts = [];
  page.on('request', r => { if (r.method()==='POST') posts.push(new URL(r.url()).pathname); });
  await page.selectOption('#langSelect','mr');
  await page.route('**/reports', r => r.fulfill({status:422,json:{detail:[{msg:'SECRET'}]}}));
  await page.fill('#questionInput','पाणी');
  await page.click('#reportSubmitBtn');
  await page.getByRole('button',{name:'अहवाल तपासा'}).click();
  await page.locator('#questionInput').press('Enter');
  await expect(page.locator('#questionInput')).toHaveValue('पाणी');
  expect(posts).toEqual(['/reports']);
});

test('D07 single browser replay through FastAPI after refresh, switch and idle', async ({page}) => {
  const errors = [], posts = [];
  page.on('pageerror', e => errors.push(e.name));
  page.on('request', r => { if (r.url().endsWith('/ask')) posts.push(r.postDataJSON().question); });
  await page.route('https://**', r => r.abort());
  await page.goto('/ui');
  const answers = page.locator('#chatStream .formatted-answer');
  const input = page.locator('#questionInput');
  await input.fill('First question');
  await input.press('Enter');
  await expect(answers).toHaveCount(1);
  await page.reload();
  await expect(answers).toHaveCount(1);
  await ask(page,'Second question');
  await expect(answers).toHaveCount(2);
  await newChat(page);
  await ask(page,'Other question');
  await expect(answers).toHaveCount(1);
  await chooseChat(page,'First question');
  await ask(page,'Follow up');
  await expect(answers).toHaveCount(3);
  await page.waitForTimeout(16000); // cross a real 15-second health poll
  await ask(page,'After idle');
  await expect(answers).toHaveCount(4);
  expect(posts).toEqual(['First question','Second question','Other question','Follow up','After idle']);
  expect(errors).toEqual([]);
});

test('D07 interrupted JSON stream recovers without exposing exceptions', async ({page}) => {
  await withStalledBody(page, '/ask', 200, async posts => {
    await page.fill('#questionInput','Interrupted');
    await page.click('#sendBtn');
    await expect(page.locator('#chatStream')).toContainText('Connection interrupted');
    await page.getByRole('button', {name:'Retry query'}).click();
    await expect(page.locator('#chatStream')).toContainText('Recovered reply');
    expect(posts).toEqual(['/ask','/ask']);
  }, '/ui', true);
});


test('document labels survive reload without exposing paths or chunk IDs', async ({page}) => {
  await openUi(page);
  await page.route('**/ask', route => route.fulfill({json:{
    answer:'Reference available.', capability:'RAG', metadata:{route:'rag'},
    sources:[{document:'raw/docs/Guide.pdf',chunk_id:42},{document:'raw/docs/Guide.pdf'},
             {document:'private/file.pdf'},{document:'private\\file.pdf'},
             {document:'Chunk 42'}, {document:123}]
  }}));
  await ask(page,'Show the reference');
  for (const reload of [false,true]) {
    if (reload) await page.reload();
    await page.locator('.evidence-summary').click();
    await expect(page.locator('.evidence-item')).toHaveText(['Guide.pdf']);
  }
});

test('citizen history expires and opt-out survives reload', async ({page}) => {
  const storage = 'mosquito_rag_conversations_v1';
  await openUi(page);
  await page.evaluate(key => localStorage.setItem(key, JSON.stringify([{
    id: 'expired', access_mode: 'citizen', title: 'Expired conversation',
    createdAt: new Date(Date.now() - 31 * 86400000).toISOString(), messages: []
  }])), storage);
  await page.reload();
  await expect(page.locator('#conversationList')).not.toContainText('Expired conversation');
  await page.locator('#sidebarToggleBtn').click();
  await page.locator('#saveCitizenHistory').uncheck();
  await page.keyboard.press('Escape');
  await ask(page, 'What can you do?');
  expect(await page.evaluate(key => localStorage.getItem(key), storage)).toBeNull();
  await page.reload();
  await expect(page.locator('#saveCitizenHistory')).not.toBeChecked();
});

for (const embedded of [false, true]) {
  test('provider recovery on ' + (embedded ? 'embedded dashboard' : 'mobile chat'), async ({page}) => {
    await page.setViewportSize({width: 390, height: 844});
    await page.route('https://**', route => route.abort());
    await page.route('**/health/ready', route => route.fulfill({json: {
      status: 'ready', external_text: true,
      text_provider: {provider: 'compatible', available: true, check: 'configuration_only'}
    }}));
    let calls = 0;
    await page.route('**/ask', route => ++calls === 1
      ? route.fulfill({status: 503, headers: {'Retry-After':'5'}, json: {
        metadata: {error_type:'llm_unavailable', provider_error:'rate_limit'}, detail:'private error'}})
      : route.fulfill({json: {answer:'Recovered answer', sources:[], metadata:{route:'general'}}}));
    if (embedded) {
      await page.route('**/fixture-host', route => route.fulfill({contentType:'text/html',
        body:'<style>body{margin:0}iframe{border:0;width:100%;height:100vh}</style><iframe sandbox="allow-scripts allow-same-origin allow-forms allow-downloads" src="/dashboard"></iframe>'}));
      await page.goto('/fixture-host');
      await page.frameLocator('iframe').locator('a[href="/ui"]').click();
    } else await page.goto('/ui');
    const ui = embedded ? page.frameLocator('iframe') : page;
    await expect(ui.locator('#statusIndicator')).toContainText('Configured');
    await ui.locator('#questionInput').fill('Hello');
    await ui.locator('#sendBtn').click();
    await expect(ui.locator('#chatStream')).toContainText('Try again in 5 seconds');
    await expect(ui.locator('#chatStream')).not.toContainText('private error');
    await ui.getByRole('button', {name:'Retry query'}).click();
    await expect(ui.locator('#chatStream')).toContainText('Recovered answer');
    await expect(ui.locator('#questionInput')).toBeEnabled();
    expect(calls).toBe(2);
  });
}

test('a completed chat preserves trust dialog focus', async ({page}) => {
  await openUi(page);
  let release;
  const pending = new Promise(resolve => { release = resolve; });
  await page.route('**/ask', async route => {
    await pending;
    await route.fulfill({json: {answer:'Delayed answer'}});
  });
  await page.locator('#questionInput').fill('Hello');
  await page.locator('#sendBtn').click();
  await page.locator('#sovereigntyToggleBtn').click();
  await expect(page.locator('#sovereigntyCloseBtn')).toBeFocused();
  release();
  await expect(page.locator('#sendBtn')).toBeEnabled();
  await expect(page.locator('#sovereigntyCloseBtn')).toBeFocused();
});

for (const [lang, ready, setup, badge, sources] of [
  ['en', 'Configured', 'administrator', 'Demo data', 'Sources'],
  ['hi', 'कॉन्फ़िगर', 'व्यवस्थापक', 'डेमो डेटा', 'स्रोत'],
  ['mr', 'संरचित', 'प्रशासक', 'नमुना माहिती', 'संदर्भ'],
]) {
  test('localized provider and provenance at mobile width ' + lang, async ({page}) => {
    await page.setViewportSize({width: 360, height: 780});
    await page.route('https://**', r => r.abort());
    await page.route('**/health/ready', r => r.fulfill({json: {
      status:'ready', external_text:true, text_provider:{check:'configuration_only', available:true}
    }}));
    let calls = 0;
    await page.route('**/ask', r => ++calls === 1
      ? r.fulfill({status:503, json:{metadata:{error_type:'llm_unavailable',provider_error:'credentials'}}})
      : r.fulfill({json:{answer:'Sample', sources:[{document:'guide.pdf'}],
          metadata:{language:lang, route:'structured', data_provenance:'synthetic_demo_surveillance_database'}}}));
    await page.goto('/ui');
    await page.locator('#langSelect').selectOption(lang);
    await expect(page.locator('#statusIndicator')).toContainText(ready);
    await page.locator('#questionInput').fill('Hello');
    await page.locator('#questionInput').press('Enter');
    await expect(page.locator('#chatStream')).toContainText(setup);
    await expect(page.locator('#chatStream .msg-row.assistant button[data-query="Hello"]')).toHaveCount(0);
    await ask(page, 'Demo figures');
    await expect(page.locator('.demo-note')).toContainText(badge);
    await expect(page.locator('.evidence-summary')).toContainText(sources);
    await page.locator('.evidence-summary').press('Enter');
    await expect(page.locator('.evidence-list')).toContainText('guide.pdf');
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(360);
  });
}
