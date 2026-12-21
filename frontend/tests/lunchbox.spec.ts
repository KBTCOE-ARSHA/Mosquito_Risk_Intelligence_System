import { test, expect } from '@playwright/test';
import type { Page } from '@playwright/test';

async function mockLunchBox(page: Page) {
  const state = { signedIn: false, failLogout: false, failReads: false, sessionAvailable: true, signIns: 0 };
  const campus = { id: 'campus-test', code: 'KBTCOE', name: 'KBTCOE', surveys: [{ id: 'survey-test', name: 'First survey', capture_date: '2026-08-19' }], ground_verification: 'not_recorded', areas: ['A','B','C','D'].map((code, index) => ({ id: code, name: `Area ${code}`, raw_images: [100,18,248,8][index], processed_assets: 6 })) };
  await page.route('**/api/**', async route => {
    const request = route.request();
    const url = new URL(request.url());
    if (url.pathname === '/api/operator-session') {
      if (!state.sessionAvailable) return route.fulfill({ status: 404, json: { detail: 'Not Found' } });
      if (request.method() === 'POST') {
        state.signIns++;
        expect(request.headers()['x-lunchbox-session']).toBe('1');
        if (request.headers().authorization !== 'Bearer synthetic-test-token') return route.fulfill({ status: 401, json: { detail: 'Unauthorized' } });
        state.signedIn = true;
        return route.fulfill({ headers: { 'Set-Cookie': 'lunchbox_session=synthetic-session; Path=/api; HttpOnly; SameSite=Strict' }, json: { authenticated: true, expires_at: new Date(Date.now() + 8 * 60 * 60 * 1000).toISOString() } });
      }
      if (request.method() === 'DELETE') {
        if (state.failLogout) return route.fulfill({ status: 503, json: { detail: 'Unavailable' } });
        state.signedIn = false;
        return route.fulfill({ headers: { 'Set-Cookie': 'lunchbox_session=; Path=/api; Max-Age=0; HttpOnly; SameSite=Strict' }, json: { authenticated: false } });
      }
      return route.fulfill({ json: state.signedIn
        ? { authenticated: true, expires_at: new Date(Date.now() + 8 * 60 * 60 * 1000).toISOString() }
        : { authenticated: false } });
    }
    expect(request.headers().authorization).toBeUndefined();
    if (!state.signedIn) return route.fulfill({ status: 401, json: { detail: 'Unauthorized' } });
    expect(request.headers().cookie).toContain('lunchbox_session=synthetic-session');
    if (state.failReads) return route.fulfill({ status: 503, json: { detail: 'Unavailable' } });
    if (url.pathname === '/api/campuses') return route.fulfill({ json: [campus] });
    if (url.pathname.startsWith('/api/campuses/')) return route.fulfill({ json: campus });
    if (url.pathname === '/api/lunchbox/devices') return route.fulfill({ json: [] });
    const testRows = url.searchParams.get('include_test') === 'true' ? [{ id: 'simulated', device_label: 'SIMULATED TEST', observed_at: '2026-10-21T01:00:00Z', received_at: '2026-10-21T02:00:00Z', is_test: true, review_status: 'unreviewed', image_status: 'stored', payload: { count_basis: 'frame_count', processing_status: 'ok', mosquito_count: 3, interval_start: '2026-10-21T00:59:00Z', interval_end: '2026-10-21T01:00:00Z', species_counts: [{ label: 'unknown', count: 3, confidence: null }], model_name: 'synthetic', model_version: 'test' } }] : [];
    return route.fulfill({ json: testRows });
  });
  return state;
}

test('LunchBox exchanges the token for a private session and separates simulated observations', async ({ page }) => {
  await mockLunchBox(page);
  await page.goto('/lunchbox');
  await expect(page.getByRole('heading', { name: 'KBTCOE · LunchBox' })).toBeVisible();
  await expect(page.getByLabel('Operator token', { exact: true })).toBeEnabled();
  await page.screenshot({ path: 'test-results/lunchbox-sign-in-desktop.png', fullPage: true });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.screenshot({ path: 'test-results/lunchbox-sign-in-mobile.png', fullPage: true });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBeTruthy();
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.getByLabel('Operator token', { exact: true }).fill('wrong-token');
  await page.getByRole('button', { name: 'Connect to server' }).click();
  await expect(page.getByRole('alert')).toContainText('Access denied');
  await expect(page.getByLabel('Operator token', { exact: true })).toHaveValue('');
  await page.getByLabel('Operator token', { exact: true }).fill('synthetic-test-token');
  await page.getByRole('button', { name: 'Connect to server' }).click();
  await expect(page.getByRole('heading', { name: 'No field observations received' })).toBeVisible();
  await expect(page.getByText('248 original images', { exact: true })).toBeVisible();
  await expect(page.getByText('Ground verification not recorded', { exact: true })).toBeVisible();
  await page.getByLabel('Show simulated test records').check();
  await expect(page.getByText('Simulated test · Unreviewed', { exact: true })).toBeVisible();
  await expect(page.getByText('Predicted unknown: 3', { exact: true })).toBeVisible();
  await expect(page.getByText('3 mosquitoes', { exact: true })).toBeVisible();
  expect(await page.evaluate(() => Object.keys(localStorage).length + Object.keys(sessionStorage).length)).toBe(0);
  await page.setViewportSize({ width: 390, height: 844 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBeTruthy();
  await page.screenshot({ path: 'test-results/kbtcoe-lunchbox-mobile.png', fullPage: true });
  await page.getByRole('button', { name: 'Sign out', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Connect to view stored records' })).toBeVisible();
  await expect(page.getByLabel('Operator token', { exact: true })).toHaveValue('');
});

test('session survives navigation and reload, stays HttpOnly and ends on sign-out', async ({ page, context }) => {
  const state = await mockLunchBox(page);
  await page.goto('/lunchbox');
  await page.getByLabel('Operator token', { exact: true }).fill('synthetic-test-token');
  await page.getByRole('button', { name: 'Connect to server' }).click();
  await expect(page.getByText('Signed in · Private pilot')).toBeVisible();
  await page.getByRole('link', { name: 'Overview', exact: true }).click();
  await page.getByRole('navigation', { name: 'Primary navigation' }).getByRole('link', { name: 'LunchBox', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'No field observations received' })).toBeVisible();
  await page.reload();
  await expect(page.getByRole('heading', { name: 'No field observations received' })).toBeVisible();
  expect(state.signIns).toBe(1);
  const cookie = (await context.cookies()).find(value => value.name === 'lunchbox_session');
  expect(cookie).toMatchObject({ httpOnly: true, sameSite: 'Strict', path: '/api' });
  expect(await page.evaluate(() => document.cookie)).not.toContain('lunchbox_session');
  expect(await page.evaluate(() => Object.keys(localStorage).length + Object.keys(sessionStorage).length)).toBe(0);
  await page.screenshot({ path: 'test-results/lunchbox-session-desktop.png', fullPage: true });
  await page.getByRole('button', { name: 'Sign out', exact: true }).click();
  await page.reload();
  await expect(page.getByRole('heading', { name: 'Sign in to LunchBox' })).toBeVisible();
  expect((await context.cookies()).some(value => value.name === 'lunchbox_session')).toBe(false);
});

test('expired access clears records and returns directly to sign-in', async ({ page }) => {
  const state = await mockLunchBox(page);
  await page.goto('/lunchbox');
  await page.getByLabel('Operator token', { exact: true }).fill('synthetic-test-token');
  await page.getByRole('button', { name: 'Connect to server' }).click();
  await expect(page.getByText('248 original images', { exact: true })).toBeVisible();
  state.signedIn = false;
  await page.getByRole('button', { name: 'Refresh', exact: true }).click();
  await expect(page.getByRole('alert')).toContainText('session has expired or ended');
  await expect(page.getByLabel('Operator token', { exact: true })).toBeVisible();
  await expect(page.getByText('248 original images', { exact: true })).toHaveCount(0);
});

test('local session expiry removes private records without waiting for a refresh', async ({ page }) => {
  await page.clock.install();
  await mockLunchBox(page);
  await page.goto('/lunchbox');
  await page.getByLabel('Operator token', { exact: true }).fill('synthetic-test-token');
  await page.getByRole('button', { name: 'Connect to server' }).click();
  await expect(page.getByText('248 original images', { exact: true })).toBeVisible();
  await page.clock.fastForward(8 * 60 * 60 * 1000 + 100);
  await expect(page.getByRole('alert')).toContainText('session has expired');
  await expect(page.getByText('248 original images', { exact: true })).toHaveCount(0);
});

test('unavailable sessions explain the required backend update', async ({ page }) => {
  const state = await mockLunchBox(page);
  state.sessionAvailable = false;
  await page.goto('/lunchbox');
  await expect(page.getByRole('alert')).toContainText('storage API needs the session update');
  await expect(page.getByLabel('Operator token', { exact: true })).toBeEnabled();
});

test('failed sign-out stays explicit and can be retried', async ({ page }) => {
  const state = await mockLunchBox(page);
  await page.goto('/lunchbox');
  await page.getByLabel('Operator token', { exact: true }).fill('synthetic-test-token');
  await page.getByRole('button', { name: 'Connect to server' }).click();
  await expect(page.getByText('Signed in · Private pilot')).toBeVisible();
  state.failLogout = true;
  await page.getByRole('button', { name: 'Sign out', exact: true }).click();
  await expect(page.getByRole('alert')).toContainText('Sign-out could not be confirmed');
  await expect(page.getByRole('button', { name: 'Sign out', exact: true })).toBeEnabled();
  state.failLogout = false;
  await page.getByRole('button', { name: 'Sign out', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Sign in to LunchBox' })).toBeVisible();
});
