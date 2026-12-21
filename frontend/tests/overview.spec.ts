import { test, expect } from '@playwright/test';

for (const width of [1440, 390]) test(`system homepage and navigation at ${width}px`, async ({ page }) => {
  await page.setViewportSize({ width, height: 900 });
  await page.route('**/health/live', route => route.fulfill({ json: { status: 'alive' } }));
  await page.goto('/');
  await expect(page.getByRole('heading', { level: 1 })).toContainText('Understand the evidence.');
  await page.getByRole('link', { name: 'Choose a workspace' }).click();
  await expect(page.getByRole('heading', { name: 'Where would you like to work?' })).toBeInViewport();
  for (const name of ['Open Sites & Map', 'Open LunchBox', 'Open Assistant', 'Open staff review']) {
    await expect(page.getByRole('link', { name, exact: true })).toBeVisible();
  }
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await page.evaluate(() => window.scrollTo(0, 0));
  await expect(page.locator('.workspace-header')).toBeInViewport();
  await page.screenshot({ path: `test-results/overview-${width}.png`, fullPage: true });
  if (width === 390) {
    const menu = page.getByRole('button', { name: 'Menu', exact: true });
    await menu.click();
    await page.getByRole('navigation').getByRole('link', { name: 'Overview', exact: true }).focus();
    await page.keyboard.press('Escape');
    await expect(menu).toBeFocused();
    await menu.click();
  }
  await page.getByRole('navigation', { name: 'Primary navigation' }).getByRole('link', { name: 'ARSHA Assistant' }).click();
  await expect(page).toHaveURL(/assistant/);
});

test('system entry points work independently of survey catalog availability', async ({ page }) => {
  let catalogRequests = 0;
  await page.route('**/data/aerial-findings.json', route => { catalogRequests++; return route.fulfill({ status: 503 }); });
  await page.route('**/health/live', route => route.fulfill({ status: 503 }));
  await page.route('**/dashboard', route => route.fulfill({ status: 503 }));
  await page.route('**/api/**', route => route.fulfill({ status: 401 }));
  await page.goto('/');
  await expect(page.getByText('Field verification & response workflow · In development')).toBeVisible();
  expect(catalogRequests).toBe(0);
  for (const [name, path] of [['Open Sites & Map', '/sites'], ['Open LunchBox', '/lunchbox'], ['Open Assistant', '/assistant'], ['Open staff review', '/staff-review']]) {
    await page.getByRole('link', { name, exact: true }).click();
    await expect(page).toHaveURL(new RegExp(`${path}$`));
    await page.goto('/');
  }
});

test('location-filter deep links still survive map reload', async ({ page }) => {
  await page.goto('/sites?location=awaiting_location_review');
  await expect(page.getByText('37/58 findings', { exact: true })).toBeVisible();
  await page.reload();
  await expect(page.getByText('37/58 findings', { exact: true })).toBeVisible();
});

test('homepage reflows at a narrow zoom-equivalent viewport', async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 720 });
  await page.goto('/');
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await page.keyboard.press('Tab');
  await expect(page.getByRole('link', { name: 'Skip to content' })).toBeFocused();
  await page.keyboard.press('Enter');
  await expect(page.locator('#main-content')).toBeFocused();
});
