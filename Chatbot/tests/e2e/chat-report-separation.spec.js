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
 await expect(page.locator('#questionInput')).toBeEnabled();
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
 await expect(page.locator('#sendBtn')).toBeDisabled();
 await page.locator('#askForm').evaluate(form => form.requestSubmit());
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
 await expect(page.locator('#questionInput')).toBeEnabled();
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
 await page.reload();
 await expect(page.locator('#sendBtn')).toBeDisabled();
 await ask(page,'Does that include fogging?');
 expect(bodies[0].conversation_id).toBeUndefined();
 expect(bodies[1].conversation_id).toBe('server-public-1');
 await page.locator('#sidebarToggleBtn').click();
 await page.locator('#newChatBtn').click();
 await ask(page,'What is dengue?');
 expect(bodies[2].conversation_id).toBeUndefined();
 const stored=await page.evaluate(()=>localStorage.getItem('mosquito_rag_conversations_v1'));
 expect(stored).toContain('server-public-1');
 expect(stored).toContain('server-public-2');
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
