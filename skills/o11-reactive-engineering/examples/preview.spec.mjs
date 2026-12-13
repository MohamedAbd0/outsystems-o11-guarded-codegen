import { test, expect } from '@playwright/test';

// Synthetic fixture contract. Adapt these test IDs and the build marker to the
// published rehearsal app. Seed the following two displayed catalogue entries.
test('the second row previews the selected recording on the expected build', async ({ page }) => {
  const { MUSIC_DEMO_URL: url, MUSIC_DEMO_BUILD: build } = process.env;
  if (!url || !build) throw new Error('Supply the demo URL and expected deployed build.');
  await page.goto(url);
  await expect(page.getByTestId('build-marker')).toHaveText(build);
  const rows = page.getByTestId('track-row');
  await expect(rows).toHaveCount(2);
  await expect(rows.nth(0)).toContainText('Glass Waltz');
  await expect(rows.nth(1)).toContainText('Copper Moon');
  await rows.nth(1).getByRole('button', { name: 'Preview', exact: true }).click();
  await expect(page.getByTestId('playing-track')).toHaveText('Copper Moon');
});
