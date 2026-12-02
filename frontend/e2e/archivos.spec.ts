import { expect, test } from '@playwright/test';
import { resolve } from 'node:path';

test('importa un documento Word desde el panel y recupera su texto', async ({ page }) => {
  await page.goto('/');
  await page.getByRole('button', { name: 'Administración' }).click();
  await page.getByRole('button', { name: 'Importar', exact: true }).click();
  await expect(page.getByText('PDF, DOCX, XLSX o PPTX (hasta 500 MiB)')).toBeVisible();
  await page.getByLabel('PDF, DOCX, XLSX o PPTX').setInputFiles(resolve('../tests/fixtures/archivos/brw-fixture.docx'));
  await page.getByRole('button', { name: 'Importar', exact: true }).last().click();
  await expect(page.getByText(/indexado · \d+ caracteres/)).toBeVisible({ timeout: 35000 });
  if (process.env['BRW_CAPTURAS']) {
    await page.screenshot({
      path: resolve(process.env['BRW_CAPTURAS'], '03-administracion-importacion.png'),
      fullPage: true, animations: 'disabled',
    });
  }
  await page.getByRole('button', { name: 'Documentos indexados' }).click();
  await expect(page.getByRole('heading', { name: 'Archivos indexados' })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'brw-fixture', exact: true })).toBeVisible();
  await page.getByRole('navigation', { name: 'Navegación principal' }).getByRole('button', { name: 'Buscar' }).click();
  const input = page.getByRole('searchbox', { name: 'Consulta' });
  await input.fill('"cuaderno cenital"');
  await input.press('Enter');
  await expect(page.getByRole('heading', { name: 'brw-fixture', exact: true })).toBeVisible();
  await expect(page.getByRole('link', { name: 'Ver XML' })).toHaveAttribute('href', /\/api\/buscar\.xml/);
});
