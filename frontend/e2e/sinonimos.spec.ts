import { expect, test } from '@playwright/test';

test('activa y desactiva la expansión con el mismo texto', async ({ page }) => {
  await page.goto('/');
  const input = page.getByRole('searchbox', { name: 'Consulta' });
  await input.fill('automóvil');
  await input.press('Enter');
  await expect(page.getByRole('heading', { name: 'El coche', exact: true })).toBeVisible();
  const response = page.waitForResponse(result => result.url().includes('sinonimos=false') && result.ok());
  await page.getByRole('checkbox', { name: 'Expandir sinónimos' }).uncheck();
  await response;
  await expect(page.getByRole('heading', { name: 'El coche', exact: true })).toHaveCount(0);
  await expect(input).toHaveValue('automóvil');
});
