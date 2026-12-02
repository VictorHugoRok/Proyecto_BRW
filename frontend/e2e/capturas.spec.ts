import { mkdirSync } from 'node:fs';
import { resolve } from 'node:path';
import { expect, test } from '@playwright/test';

test('captura resultados, facetas y corrección reales', async ({ page }, testInfo) => {
  const directory = process.env['BRW_CAPTURAS'] ?? testInfo.outputPath('capturas');
  mkdirSync(directory, { recursive: true });
  await page.setViewportSize({ width: 1366, height: 900 });
  await page.goto('/');
  const search = page.getByRole('searchbox', { name: 'Consulta' });
  await search.fill('energía solar');
  await search.press('Enter');
  await expect(page.getByRole('heading', { name: 'Energía solar en viviendas' })).toBeVisible();
  await expect(page.getByRole('complementary', { name: 'Filtros' })).toBeVisible();
  await expect(page.locator('mark').first()).toBeVisible();
  await page.screenshot({ path: resolve(directory, '01-resultados-facetas.png'), fullPage: true, animations: 'disabled' });
  await search.fill('heliotrooia');
  await search.press('Enter');
  await expect(page.getByRole('button', { name: 'heliotropia', exact: true })).toBeVisible();
  await page.screenshot({ path: resolve(directory, '02-correccion.png'), fullPage: true, animations: 'disabled' });
  await page.getByRole('button', { name: 'Administración' }).click();
  await expect(page.getByRole('heading', { name: 'Importar archivo' })).toBeVisible();
  await page.screenshot({ path: resolve(directory, '03-administracion.png'), fullPage: true, animations: 'disabled' });
});
