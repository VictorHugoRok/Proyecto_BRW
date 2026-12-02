import { expect, test } from '@playwright/test';

test('resalta el fragmento de Solr y presenta las etiquetas como texto', async ({ page }) => {
  await page.goto('/');
  const input = page.getByRole('searchbox', { name: 'Consulta' });
  await input.fill('mirador');
  await input.press('Enter');
  await expect(page.locator('li').filter({ hasText: 'brwsoloencabezado' }).locator('mark')).toHaveText('mirador');
  await expect(page.getByText(/<b>literal<\/b>/)).toBeVisible();
  await expect(page.locator('.fragmento b')).toHaveCount(0);
});
