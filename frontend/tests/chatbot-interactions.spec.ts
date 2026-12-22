import { readFileSync } from 'node:fs';
import { test, expect, type Page } from '@playwright/test';

const asset = (name: string) => readFileSync(new URL(`../../Chatbot/static/${name}`, import.meta.url), 'utf8');
const answer = (text = 'Hello from ARSHA', id = 'server-conversation') => ({
  answer: text, sources: [], metadata: {}, conversation_id: id,
});

async function chatbot(page: Page) {
  await page.route('**/ui', route => route.fulfill({ contentType: 'text/html', body: asset('index.html') }));
  await page.route('**/static/app.js?*', route => route.fulfill({ contentType: 'text/javascript', body: asset('app.js') }));
  await page.route('**/static/style.css?*', route => route.fulfill({ contentType: 'text/css', body: asset('style.css') }));
  await page.route('**/health/ready', route => route.fulfill({ json: { status: 'ready' } }));
  await page.route('**/health/live', route => route.fulfill({ json: { status: 'alive' } }));
  await page.route('https://fonts.googleapis.com/**', route => route.abort());
  await page.route('https://fonts.gstatic.com/**', route => route.abort());
  // Preserve standalone-client regression coverage separately from the native React page.
  await page.route('**/standalone-chatbot-test', route => route.fulfill({ contentType: 'text/html', body: '<iframe title="Standalone Chatbot" src="/ui" style="width:100%;height:850px;border:0"></iframe>' }));
  await page.goto('/standalone-chatbot-test');
  return page.frameLocator('iframe');
}

for (const width of [1440, 390]) test(`real chat Send, reload, Enter and New Chat at ${width}px`, async ({ page }) => {
  await page.setViewportSize({ width, height: 900 });
  const errors: string[] = [];
  page.on('pageerror', error => errors.push(error.message));
  const requests: Record<string, unknown>[] = [];
  await page.route('**/ask', route => {
    requests.push(route.request().postDataJSON() as Record<string, unknown>);
    return route.fulfill({ json: answer() });
  });
  let frame = await chatbot(page);
  const input = () => frame.getByRole('textbox', { name: 'Message input' });
  await input().fill('hello');
  await frame.getByRole('button', { name: 'Send message' }).click();
  await expect(frame.locator('.formatted-answer')).toHaveText('Hello from ARSHA');
  const beforeReload = await page.evaluate(() => JSON.parse(localStorage.getItem('mosquito_rag_conversations_v1') || '[]'));
  expect(beforeReload[0].serverConversationId).toBe('server-conversation');
  // Saved assistant history previously threw before the send listeners were attached.
  await page.reload();
  frame = page.frameLocator('iframe');
  await expect(frame.locator('.formatted-answer')).toHaveText('Hello from ARSHA');
  await expect(frame.getByRole('button', { name: 'Send message' })).toBeDisabled();
  await frame.locator('#askForm').evaluate((form: HTMLFormElement) => form.requestSubmit());
  await input().press('Enter');
  await expect(frame.locator('.msg-row')).toHaveCount(2);
  expect(requests).toHaveLength(1);
  await input().fill('follow up');
  await input().press('Shift+Enter');
  await expect(input()).toHaveValue('follow up\n');
  expect(requests).toHaveLength(1);
  await input().press('Enter');
  await expect(frame.locator('.formatted-answer')).toHaveCount(2);
  expect(requests[1].conversation_id).toBe('server-conversation');
  await input().fill('another follow up');
  await input().press('Enter');
  await expect(frame.locator('.formatted-answer')).toHaveCount(3);
  expect(requests[2].conversation_id).toBe('server-conversation');
  await frame.getByRole('button', { name: 'Open navigation and conversations' }).click();
  await frame.getByRole('button', { name: 'Start new conversation' }).click();
  await expect(frame.locator('.msg-row')).toHaveCount(0);
  await input().fill('fresh question');
  await input().press('Enter');
  await expect(frame.locator('.formatted-answer')).toHaveCount(1);
  expect(requests[3]).not.toHaveProperty('conversation_id');
  await frame.getByRole('button', { name: 'Clear chat', exact: true }).click();
  await input().fill('after clear');
  await input().press('Enter');
  await expect(frame.locator('.formatted-answer')).toHaveCount(1);
  expect(requests[4]).not.toHaveProperty('conversation_id');
  await expect(page).toHaveURL(/\/standalone-chatbot-test$/);
  expect(page.frames()).toHaveLength(2);
  expect(errors).toEqual([]);
  await expect.poll(() => frame.locator('#sidebar').evaluate(element => element.getBoundingClientRect().right)).toBeLessThanOrEqual(1);
  await page.screenshot({ path: `test-results/chatbot-interactions-${width}.png`, fullPage: true });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
});

test('New Chat cancels a pending request and leaves the composer ready', async ({ page }) => {
  let release!: () => void;
  const pending = new Promise<void>(resolve => { release = resolve; });
  let count = 0;
  await page.route('**/ask', async route => {
    count++;
    if (count === 1) await pending;
    await route.fulfill({ json: answer(count === 1 ? 'Old answer' : 'New answer') }).catch(() => {});
  });
  const frame = await chatbot(page);
  const input = frame.getByRole('textbox', { name: 'Message input' });
  await input.fill('slow question');
  await input.press('Enter');
  await expect(input).toBeDisabled();
  await frame.getByRole('button', { name: 'Open navigation and conversations' }).click();
  await frame.getByRole('button', { name: 'Start new conversation' }).click();
  await expect(input).toBeEnabled();
  release();
  await input.fill('new question');
  await input.press('Enter');
  await expect(frame.locator('.formatted-answer')).toHaveText('New answer');
  await expect(frame.locator('.msg-row.user')).toHaveCount(1);
});

test('empty input, IME composition, API errors and retry remain usable', async ({ page }) => {
  let count = 0;
  await page.route('**/ask', route => {
    count++;
    return route.fulfill(count === 1 ? { status: 503, json: { detail: 'Temporarily unavailable' } } : { json: answer() });
  });
  const frame = await chatbot(page);
  const input = frame.getByRole('textbox', { name: 'Message input' });
  await expect(frame.getByRole('button', { name: 'Send message' })).toBeDisabled();
  await frame.locator('#askForm').evaluate((form: HTMLFormElement) => form.requestSubmit());
  await input.fill('   ');
  await input.press('Enter');
  await input.fill('मराठी');
  await input.dispatchEvent('keydown', { key: 'Enter', isComposing: true });
  expect(count).toBe(0);
  await input.press('Enter');
  await expect(frame.getByText('Temporarily unavailable', { exact: false })).toBeVisible();
  await expect(input).toBeEnabled();
  await frame.getByRole('button', { name: 'Retry query' }).click();
  await expect(frame.locator('.formatted-answer').last()).toHaveText('Hello from ARSHA');
  expect(count).toBe(2);
});

test('refresh restores the selected older chat and its own server context', async ({ page }) => {
  const requests: Record<string, unknown>[] = [];
  await page.route('**/ask', route => {
    const body = route.request().postDataJSON() as Record<string, unknown>;
    requests.push(body);
    return route.fulfill({ json: answer(String(body.question), body.question === 'first topic' ? 'context-first' : 'context-second') });
  });
  let frame = await chatbot(page);
  await frame.locator('#questionInput').fill('first topic');
  await frame.locator('#questionInput').press('Enter');
  await expect(frame.locator('.formatted-answer')).toHaveText('first topic');
  await frame.locator('#sidebarToggleBtn').click();
  await frame.locator('#newChatBtn').click();
  await frame.locator('#questionInput').fill('second topic');
  await frame.locator('#questionInput').press('Enter');
  await expect(frame.locator('.formatted-answer')).toHaveText('second topic');
  await frame.locator('#sidebarToggleBtn').click();
  await frame.locator('.conv-title').filter({ hasText: /^first topic$/ }).click();
  await page.reload();
  frame = page.frameLocator('iframe');
  await expect(frame.locator('.formatted-answer')).toHaveText('first topic');
  await frame.locator('#questionInput').fill('follow up on first');
  await frame.locator('#questionInput').press('Enter');
  await expect(frame.locator('.formatted-answer')).toHaveCount(2);
  expect(requests[2].conversation_id).toBe('context-first');
});

test('refresh during a pending reply explains interruption and never auto-submits', async ({ page }) => {
  let count = 0;
  await page.route('**/ask', route => {
    count++;
    if (count === 1) return; // Request remains pending until navigation cancels it.
    return route.fulfill({ json: answer('Retried answer') });
  });
  let frame = await chatbot(page);
  await frame.locator('#questionInput').fill('Hello Arsha');
  await frame.locator('#questionInput').press('Enter');
  await expect(frame.locator('#questionInput')).toBeDisabled();
  await expect.poll(() => count).toBe(1);
  await page.reload();
  frame = page.frameLocator('iframe');
  await expect(frame.getByRole('log', { name: 'Conversation messages' }).getByText('The previous reply was interrupted')).toBeVisible();
  await expect(frame.locator('#sendBtn')).toBeDisabled();
  await frame.locator('#askForm').evaluate((form: HTMLFormElement) => form.requestSubmit());
  expect(count).toBe(1);
  await frame.getByRole('button', { name: 'Retry query' }).click();
  await expect(frame.locator('.formatted-answer').last()).toHaveText('Retried answer');
  expect(count).toBe(2);
  await page.reload();
  await expect(page.frameLocator('iframe').getByText('The previous reply was interrupted', { exact: false })).toHaveCount(0);
  await expect(page.frameLocator('iframe').locator('.formatted-answer')).toHaveText('Retried answer');
});

test('expired server context is disclosed without losing saved messages', async ({ page }) => {
  let count = 0;
  await page.route('**/ask', route => route.fulfill({ json: {
    ...answer(++count === 1 ? 'First answer' : 'Please name the earlier topic'), conversation_reset: count > 1,
  } }));
  let frame = await chatbot(page);
  await frame.locator('#questionInput').fill('first');
  await frame.locator('#questionInput').press('Enter');
  await expect(frame.locator('.formatted-answer')).toHaveText('First answer');
  await page.reload();
  frame = page.frameLocator('iframe');
  await frame.locator('#questionInput').fill('follow up');
  await frame.locator('#questionInput').press('Enter');
  await expect(frame.getByRole('log', { name: 'Conversation messages' }).getByText('Earlier conversation context has expired.')).toBeVisible();
  await expect(frame.locator('.formatted-answer').first()).toHaveText('First answer');
});

test('React fallback HTML cannot recursively embed the dashboard', async ({ page }) => {
  await page.route('**/dashboard', route => route.fulfill({ contentType: 'text/html', body: '<div id="root"></div>' }));
  await page.goto('/staff-review');
  await expect(page.getByRole('heading', { name: 'Staff review is currently unavailable' })).toBeVisible();
  await expect(page.locator('iframe')).toHaveCount(0);
});

test('legacy history stays readable without pretending its missing context was restored', async ({ page }) => {
  await page.addInitScript(() => {
    localStorage.setItem('mosquito_rag_conversations_v1', JSON.stringify([{
      id: 'legacy', access_mode: 'citizen', title: 'Earlier chat', messages: [
        { role: 'user', text: 'Earlier question' },
        { role: 'assistant', data: { answer: 'Earlier answer', sources: [], metadata: {} } },
      ],
    }]));
  });
  let count = 0;
  await page.route('**/ask', route => { count++; return route.fulfill({ json: answer() }); });
  const frame = await chatbot(page);
  // The live region can announce the warning while it is visible in the log.
  const messages = frame.getByRole('log', { name: 'Conversation messages' });
  await expect(messages.getByText('Earlier answer', { exact: true })).toBeVisible();
  await expect(messages.getByText('This saved chat has no resumable conversation context.')).toBeVisible();
  await expect(frame.locator('#sendBtn')).toBeDisabled();
  expect(count).toBe(0);
});
