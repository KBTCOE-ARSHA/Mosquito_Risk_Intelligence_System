import { test,expect } from '@playwright/test';

test('real finding markers select the shared map card and toggle independently',async ({page}) => {
  await page.setViewportSize({width:1440,height:1000});
  await page.goto('/sites');
  await expect(page.getByRole('button',{name:'Zoom in',exact:true})).toBeEnabled({timeout:25000});
  await expect(page.locator('.surveillance-marker.finding')).toHaveCount(21);
  // The overview contains overlapping features; use the topmost rendered marker.
  await page.locator('.surveillance-marker.finding').last().click();
  await expect(page.locator('.finding-detail')).toBeVisible();
  await page.getByRole('button',{name:'Layers',exact:true}).click();
  await page.getByRole('checkbox',{name:/Drone Map overlay/}).check();
  await page.getByRole('checkbox',{name:/Aerial findings/}).uncheck();
  await expect(page.locator('.surveillance-marker.finding')).toHaveCount(0);
  await page.getByRole('checkbox',{name:/Aerial findings/}).check();
  await expect(page.locator('.surveillance-marker.finding')).toHaveCount(21);
  await page.getByRole('button',{name:'Close layers'}).click();
  await expect.poll(() => page.locator('.google-map-canvas img[src*="/drone/area-"]').count()).toBeGreaterThan(0);
  await page.screenshot({path:'test-results/findings-live-desktop.png',fullPage:true});
  await page.setViewportSize({width:390,height:1000});
  await expect(page.getByRole('button',{name:'Close finding details'})).toBeInViewport();
  await page.screenshot({path:'test-results/findings-live-mobile.png',fullPage:true});
});
