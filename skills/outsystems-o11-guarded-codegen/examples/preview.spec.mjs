import { test, expect } from '@playwright/test';

// Synthetic fixture: adapt the locators and the two entries to the app under test.
// The test IDs assume the widgets carry a data-testid attribute; without one, locate by role and text.
test('the second row previews the selected recording', async ({ page }) => {
  const url = process.env.MUSIC_DEMO_URL;
  if (!url) throw new Error('Set MUSIC_DEMO_URL to the published screen.');
  await page.goto(url);
  const rows = page.getByTestId('track-row');
  await expect(rows).toHaveCount(2);
  await expect(rows.nth(0)).toContainText('Glass Waltz');
  await expect(rows.nth(1)).toContainText('Copper Moon');
  // wire_button.py only wires the button, so seeing it does not prove which build this is: its effect below does.
  await rows.nth(1).getByRole('button', { name: 'Preview', exact: true }).click();
  await expect(page.getByTestId('playing-track')).toHaveText('Copper Moon');
});
