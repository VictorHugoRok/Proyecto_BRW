import { expect, test } from '@playwright/test';

test('selecciona una sugerencia del índice real', async ({ page }) => {
  await page.goto('/');
  const input = page.getByRole('searchbox', { name: 'Consulta' });
  await input.fill('nebu');
  await page.getByRole('button', { name: 'Nébula magnetar' }).click();
  await expect(input).toHaveValue('Nébula magnetar');
  await expect(page.getByRole('heading', { name: 'Nébula magnetar' })).toBeVisible();
});

test('descarta la respuesta si el prefijo cambió', async ({ page }) => {
  await page.goto('/');
  const input = page.getByRole('searchbox', { name: 'Consulta' });
  await input.fill('nebu');
  await expect(page.getByRole('button', { name: 'Nébula magnetar' })).toBeVisible();
  await input.fill('zzzzzz');
  await expect(page.getByRole('button', { name: 'Nébula magnetar' })).toHaveCount(0);
});
