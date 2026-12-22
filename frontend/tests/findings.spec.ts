import { test, expect } from '@playwright/test';

test('real findings use the existing map, list and detail card', async ({ page }) => {
  await page.goto('/sites');
  await expect(page.getByRole('combobox', { name:'Records', exact:true })).toHaveValue('findings');
  await expect(page.locator('.google-map-canvas')).toHaveCount(1);
  await expect(page.getByRole('link', { name:'Aerial findings', exact:true })).toHaveCount(0);
  await page.getByRole('button', { name:'Findings (58)', exact:true }).click();
  await expect(page.getByText('21 mapped · 37 awaiting location review', { exact:true })).toBeVisible();
  await page.locator('.finding-row').first().click();
  await expect(page).toHaveURL(/\/sites\?finding=AF-/);
  const detail = page.locator('.finding-detail');
  await expect(detail).toContainText('What we currently know');
  await expect(detail).toContainText('Awaiting inspection');
  await expect(detail.getByText('Mapped point',{exact:true})).toBeVisible();
  await expect(detail.getByLabel('Access token')).not.toBeVisible();
  await detail.locator('summary').first().click();
  await expect(detail.getByLabel('Access token')).toBeVisible();
  await expect(detail).not.toContainText('AI');
  await expect(detail).not.toContainText('Model confidence');
  await page.reload();
  await expect(page.locator('.finding-detail')).toBeVisible();
  await page.getByRole('button',{name:'Close finding details'}).click();
  await expect(page.locator('.finding-detail')).toHaveCount(0);
});

test('location review queue and class filters never fabricate coordinates', async ({page}) => {
  await page.goto('/sites');
  await page.getByRole('button',{name:'More filters'}).click();
  await page.getByRole('combobox',{name:'Location',exact:true}).selectOption('awaiting_location_review');
  await page.getByRole('button',{name:'Findings (37)',exact:true}).click();
  await page.locator('.finding-row').first().click();
  await expect(page.locator('.finding-detail')).toContainText('Awaiting location review');
  await expect(page.locator('.finding-detail .coord-chip')).toHaveCount(0);
  await page.getByRole('combobox',{name:'Class',exact:true}).selectOption('storage_tank');
  await expect(page.locator('.finding-row strong').first()).toHaveText('Storage tank');
  await page.getByRole('button',{name:'Layers',exact:true}).click();
  await page.getByRole('checkbox',{name:/Aerial findings/}).uncheck();
  await expect(page.locator('.finding-detail')).toBeVisible();
});

test('invalid finding catalog remains an explicit error with retry', async ({page}) => {
  await page.route('**/data/aerial-findings.json', route => route.fulfill({json:{version:1,findings:[{id:'invalid'}]}}));
  await page.goto('/sites');
  await page.getByRole('button',{name:'Findings (0)',exact:true}).click();
  await expect(page.locator('.finding-list-summary')).toContainText('Invalid or duplicate finding.');
  await expect(page.getByRole('button',{name:'Retry findings'})).toBeVisible();
});

for (const width of [1440,390]) test(`finding card fits the shared map at ${width}px`,async ({page}) => {
  await page.setViewportSize({width,height:1000});
  await page.goto('/sites?finding=AF-d73f455bdf539d5b');
  await expect(page.locator('.finding-detail')).toBeVisible();
  await expect(page.getByRole('button',{name:'Close finding details'})).toBeInViewport();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await page.screenshot({path:`test-results/findings-${width}.png`,fullPage:true});
});
