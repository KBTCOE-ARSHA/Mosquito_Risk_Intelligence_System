const { test, expect } = require('@playwright/test');
const ADMIN_HEADERS = { Authorization: 'Bearer arsha-e2e-admin-token' };
const PHOTO = Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=', 'base64');
const cases = [
 ['What can you do?', 'en', 'SYSTEM_INFO', 'ARSHA'],
 ['How do mosquitoes breed?', 'en', 'RAG', 'water'],
 ['Are there hotspots in Nashik?', 'en', 'STRUCTURED_SQL', 'synthetic'],
 ['I saw stagnant water near my home. Is that dangerous?', 'en', 'RAG', 'water'],
 ['What is dengue?', 'en', 'RAG', 'Dengue'],
 ['नाशिकमध्ये डासांची पैदास कशी थांबवायची?', 'mr', 'RAG', 'पाणी'],
 ['तू काय करू शकतोस?', 'mr', 'SYSTEM_INFO', 'ARSHA'],
 ['डेंगू से कैसे बचें?', 'hi', 'RAG', 'पानी'],
 ['नाशिक में मच्छरों के हॉटस्पॉट कहाँ हैं?', 'hi', 'STRUCTURED_SQL', 'demo'],
 ['Nashik मध्ये mosquito breeding कशी prevent करायची?', 'mr', 'RAG', 'पाणी'],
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
  expect(data.answer.toLowerCase()).toContain(fragment.toLowerCase());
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
  await expect(page.getByText('Request timed out after 60 seconds.')).toHaveCount(0);
  await page.clock.fastForward(25_000);
  await expect(page.getByText(/Request timed out after 60 seconds/)).toBeVisible();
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
async function withStalledBody(page, endpoint, status, run) {
  const http = require('node:http');
  const fs = require('node:fs');
  const assets = {
    '/ui': ['index.html', 'text/html'],
    '/static/app.js': ['app.js', 'application/javascript'],
    '/static/style.css': ['style.css', 'text/css'],
  };
  const posts = [];
  const server = http.createServer((req, res) => {
    const path = req.url.split('?')[0];
    req.resume();
    if (Object.hasOwn(assets, path)) {
      const [file, type] = assets[path];
      res.setHeader('Content-Type', type + '; charset=utf-8');
      return res.end(fs.readFileSync('static/' + file));
    }
    res.setHeader('Content-Type', 'application/json');
    if (path === '/health/ready') return res.end('{"status":"ready"}');
    if (req.method !== 'POST') return res.writeHead(404).end();
    posts.push(path);
    if (posts.length === 1 && path === endpoint) {
      res.writeHead(status);
      res.flushHeaders();
      res.write('{');
      return;
    }
    res.end(JSON.stringify({answer: 'Recovered reply', sources: [], metadata: {}}));
  });
  await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
  try {
    await page.route('https://**', route => route.abort());
    await page.clock.install();
    await page.goto('http://127.0.0.1:' + server.address().port + '/ui');
    await run(posts);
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
