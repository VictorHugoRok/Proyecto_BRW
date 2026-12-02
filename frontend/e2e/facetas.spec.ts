import { expect, test } from '@playwright/test';

test('combina facetas y navega entre páginas', async ({ page }) => {
  await page.goto('/');
  const input = page.getByRole('searchbox', { name: 'Consulta' });
  await input.fill('brwfacetas');
  await input.press('Enter');
  await expect(page.getByText('12 resultados', { exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Siguiente' }).click();
  await expect(page.getByText('Página 2')).toBeVisible();
  const filters = page.getByRole('complementary', { name: 'Filtros' });
  await filters.getByRole('button', { name: /atlas\.example/ }).click();
  await expect(page.getByText('8 resultados', { exact: true })).toBeVisible();
  await filters.getByRole('button', { name: /geografía/ }).click();
  await expect(page.getByText('4 resultados', { exact: true })).toBeVisible();
  await filters.getByRole('button', { name: 'Quitar filtros', exact: true }).click();
  await expect(page.getByText('12 resultados', { exact: true })).toBeVisible();
});
