import { test, expect, type Page } from '@playwright/test';

const reply = (answer = 'Remove standing water regularly.', id = 'context-one') => ({ answer, sources: [{ document: 'Prevention guide', page: '12' }], metadata: {}, conversation_id: id });
async function healthy(page: Page) {
  await page.route('**/health/live', route => route.fulfill({ json: { status: 'alive' } }));
}

for (const width of [1440, 390]) test(`native Assistant sends, restores context and starts fresh at ${width}px`, async ({ page }) => {
  await page.setViewportSize({ width, height: 900 });
  await healthy(page);
  const requests: Record<string, unknown>[] = [];
  await page.route('**/ask', route => {
    requests.push(route.request().postDataJSON() as Record<string, unknown>);
    return route.fulfill({ json: reply() });
  });
  await page.goto('/assistant');
  await expect(page.locator('iframe')).toHaveCount(0);
  await expect(page.getByRole('heading', { name: 'How can I help you today?' })).toBeVisible();
  await page.screenshot({ path: `test-results/assistant-welcome-${width}.png`, fullPage: true });
  const input = page.getByRole('textbox', { name: 'Message ARSHA' });
  const send = page.getByRole('button', { name: 'Send message' });
  await expect(send).toBeDisabled();
  await input.fill('   '); await input.press('Enter');
  expect(requests).toHaveLength(0);
  await page.getByRole('button', { name: 'Prevent mosquito breeding' }).click();
  await expect(input).toHaveValue('How can I prevent mosquito breeding around my home?');
  await input.dispatchEvent('keydown', { key: 'Enter', isComposing: true });
  expect(requests).toHaveLength(0);
  await input.press('Enter');
  await expect(page.getByRole('article', { name: 'ARSHA', exact: true })).toContainText('Remove standing water regularly.');
  await page.getByText('Sources · 1').click();
  await expect(page.getByText('Prevention guide · p. 12')).toBeVisible();
  await page.reload();
  await expect(page.getByText('Remove standing water regularly.')).toBeVisible();
  await input.fill('And tanks?'); await input.press('Shift+Enter');
  await expect(input).toHaveValue('And tanks?\n');
  await input.press('Enter');
  await expect(page.getByRole('article', { name: 'ARSHA', exact: true })).toHaveCount(2);
  expect(requests[1].conversation_id).toBe('context-one');
  await page.screenshot({ path: `test-results/assistant-conversation-${width}.png`, fullPage: true });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await page.getByRole('button', { name: 'New chat', exact: true }).click();
  await input.fill('Fresh topic'); await input.press('Enter');
  await expect(page.getByRole('article', { name: 'ARSHA', exact: true })).toHaveCount(1);
  expect(requests[2]).not.toHaveProperty('conversation_id');
  await page.getByRole('button', { name: 'Recent conversations', exact: true }).click();
  await page.getByRole('button', { name: 'How can I prevent mosquito breeding around my home?' }).click();
  await page.reload();
  await expect(page.getByRole('article', { name: 'ARSHA', exact: true })).toHaveCount(2);
  await page.getByRole('button', { name: 'Recent conversations', exact: true }).click();
  await page.getByRole('button', { name: 'Clear all chats in this tab' }).click();
  await page.reload();
  await expect(page.getByRole('article')).toHaveCount(0);
});

test('service loss retains transcript; API errors and malformed replies support retry', async ({ page }) => {
  await healthy(page);
  let count = 0;
  await page.route('**/ask', route => {
    count++;
    if (count === 1) return route.fulfill({ status: 503, json: { detail: 'private upstream path must not be displayed' } });
    if (count === 2) return route.fulfill({ json: { answer: 'Malformed reply' } });
    return route.fulfill({ json: { ...reply('<img src=x onerror=alert(1)> **Safe text**'), conversation_reset: true,
      metadata: { data_provenance: 'synthetic_demo_surveillance_database' } } });
  });
  await page.goto('/assistant');
  await page.getByLabel('Message ARSHA').fill('A question'); await page.getByLabel('Message ARSHA').press('Enter');
  await expect(page.getByRole('alert')).toContainText('We couldn’t get a reply.');
  await page.getByRole('button', { name: 'Retry question' }).click();
  await expect(page.getByRole('alert')).toContainText('We couldn’t get a reply.');
  await page.getByRole('button', { name: 'Retry question' }).click();
  await expect(page.getByText('Safe text')).toBeVisible();
  await expect(page.locator('.assistant-answer img')).toHaveCount(0);
  await expect(page.getByText('Demo data · These figures', { exact: false })).toBeVisible();
  await expect(page.getByText('Earlier conversation context has expired.', { exact: false })).toBeVisible();
  await expect(page.getByRole('article', { name: 'You', exact: true })).toHaveCount(1);
  await page.route('**/health/live', route => route.fulfill({ status: 503, json: {} }));
  await page.reload();
  await expect(page.getByText('The assistant service could not be reached.', { exact: false })).toBeVisible();
  await expect(page.getByText('Safe text')).toBeVisible();
  await healthy(page);
  await page.getByRole('button', { name: 'Try again' }).click();
  await expect(page.getByText('Service connected', { exact: true })).toBeVisible();
  await page.getByRole('link', { name: 'Sites & Map' }).click();
  await expect(page).toHaveURL(/\/sites$/);
});

test('refresh interrupts requests without resending; New chat discards late replies', async ({ page }) => {
  await healthy(page);
  let count = 0;
  let release!: () => void;
  const pending = new Promise<void>(resolve => { release = resolve; });
  await page.route('**/ask', async route => {
    count++;
    if (count === 1 || count === 3) await pending;
    await route.fulfill({ json: reply(count === 1 ? 'Old answer' : 'New answer') }).catch(() => {});
  });
  await page.goto('/assistant');
  const input = page.getByLabel('Message ARSHA');
  await input.fill('Slow question'); await input.press('Enter');
  await expect(page.getByRole('button', { name: 'Stop reply' })).toBeVisible();
  await page.reload();
  await expect(page.getByRole('alert')).toContainText('previous reply was interrupted');
  expect(count).toBe(1);
  await page.getByRole('button', { name: 'Retry question' }).click();
  await expect(page.getByText('New answer')).toBeVisible();
  await input.fill('Slow follow-up'); await input.press('Enter');
  await expect(page.getByRole('button', { name: 'Stop reply' })).toBeVisible();
  await page.getByRole('button', { name: 'New chat', exact: true }).click();
  release();
  await expect(input).toBeEnabled();
  await input.fill('Fresh'); await input.press('Enter');
  await expect(page.getByRole('article', { name: 'ARSHA', exact: true })).toHaveCount(1);
  await expect(page.getByText('Old answer', { exact: true })).toHaveCount(0);
});

test('health and reply timeouts leave navigation and retries usable', async ({ page }) => {
  await page.clock.install();
  await page.route('**/health/live', () => {});
  await page.route('**/ask', () => {});
  await page.goto('/assistant');
  await page.clock.runFor(8000);
  await expect(page.getByText('Service unavailable', { exact: true })).toBeVisible();
  await page.getByLabel('Message ARSHA').fill('Question'); await page.getByLabel('Message ARSHA').press('Enter');
  await page.clock.runFor(71000);
  await expect(page.getByRole('alert')).toContainText('reply took too long');
  await expect(page.getByRole('button', { name: 'Retry question' })).toBeEnabled();
  await page.getByRole('link', { name: 'Overview', exact: true }).click();
  await expect(page).toHaveURL('http://127.0.0.1:5187/');
});

test('staff review retains its authenticated standalone console and rejects React fallback', async ({ page }) => {
  let available = false;
  await page.route('**/dashboard', route => route.fulfill({ contentType: 'text/html', body: available ? '<h1>Staff console</h1>' : '<div id="root"></div>' }));
  await page.goto('/staff-review');
  await expect(page.getByRole('heading', { name: 'Staff review is currently unavailable' })).toBeVisible();
  available = true;
  await page.getByRole('button', { name: 'Try again' }).click();
  await expect(page.frameLocator('iframe').getByRole('heading', { name: 'Staff console' })).toBeVisible();
});

test('polling never removes messages and stop leaves the question available to retry', async ({ page }) => {
  await page.clock.install();
  let alive = true;
  await page.route('**/health/live', route => route.fulfill({ status: alive ? 200 : 503, json: { status: 'alive' } }));
  let count = 0;
  await page.route('**/ask', route => {
    count++;
    if (count > 1) return;
    return route.fulfill({ json: reply() });
  });
  await page.goto('/assistant');
  await page.getByLabel('Message ARSHA').fill('First question'); await page.getByLabel('Message ARSHA').press('Enter');
  await expect(page.getByText('Remove standing water regularly.')).toBeVisible();
  alive = false;
  await page.clock.runFor(16000);
  await expect(page.getByText('Service unavailable', { exact: true })).toBeVisible();
  await expect(page.getByText('Remove standing water regularly.')).toBeVisible();
  await page.getByLabel('Message ARSHA').fill('Follow up'); await page.getByLabel('Message ARSHA').press('Enter');
  await page.getByRole('button', { name: 'Stop reply' }).click();
  await expect(page.getByLabel('Message ARSHA')).toBeEnabled();
  await expect(page.getByRole('button', { name: 'Retry question' })).toBeVisible();
});

test('blocked storage still allows safe formatted answers on a small screen', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 667 });
  await page.addInitScript(() => {
    Storage.prototype.setItem = () => { throw new Error('blocked'); };
  });
  await healthy(page);
  await page.route('**/ask', route => route.fulfill({ json: reply('### Guidance\n\n- Empty containers\n- Cover tanks\n\n| Habitat | Check |\n| --- | --- |\n| Tanks | Check the lid |\n| Containers | Check for water |\n\n**Verify** the local guidance.') }));
  await page.goto('/assistant');
  await expect(page.getByText('Browser storage is unavailable.', { exact: false })).toBeVisible();
  await page.getByLabel('Message ARSHA').fill('Guidance'); await page.getByLabel('Message ARSHA').press('Enter');
  await expect(page.getByRole('table')).toBeVisible();
  await expect(page.getByRole('listitem').filter({ hasText: 'Cover tanks' })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Guidance', exact: true })).toBeVisible();
  await page.screenshot({ path: 'test-results/assistant-small-screen.png', fullPage: true });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  const bounds = await page.getByLabel('Message ARSHA').boundingBox();
  expect(bounds && bounds.y + bounds.height).toBeLessThanOrEqual(667);
});
