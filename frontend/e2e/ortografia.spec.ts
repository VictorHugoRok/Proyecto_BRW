import { expect, test } from '@playwright/test';

test('muestra la corrección antes de cambiar la consulta', async ({ page }) => {
  await page.goto('/');
  const input = page.getByRole('searchbox', { name: 'Consulta' });
  await input.fill('heliotrooia');
  await input.press('Enter');
  await expect(input).toHaveValue('heliotrooia');
  await expect(page.getByText('0 resultados', { exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'heliotropia', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Heliotropía controlada' })).toBeVisible();
  await expect(input).toHaveValue('heliotropia');
});
