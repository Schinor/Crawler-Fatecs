import { expect, test } from '@playwright/test';

import { anuncio, semRolagemHorizontal, semViolacoesDeAcessibilidade } from './apoio';

test('busca → histórico → comparar, sem login', async ({ page }) => {
  await page.goto('/');
  await expect(page.getByRole('heading', { level: 2, name: /Fatec Marília/ })).toBeVisible();
  await semViolacoesDeAcessibilidade(page);
  await semRolagemHorizontal(page);

  await page
    .getByRole('navigation', { name: 'Principal' })
    .getByRole('link', { name: 'Buscar' })
    .click();
  // Trocou de página: o foco vai para o título, e o leitor de tela percebe a página nova
  await expect(
    page.getByRole('heading', { level: 1, name: 'Buscar nos documentos' }),
  ).toBeFocused();

  // Sem acento e em minúsculas: acha "Estágio supervisionado"
  await page.getByRole('searchbox', { name: 'Buscar' }).fill('estagio supervisionado');
  await expect(anuncio(page)).toHaveText(/documentos? encontrados?/);
  await expect(page.locator('mark').first()).toBeVisible();
  await semViolacoesDeAcessibilidade(page);
  await semRolagemHorizontal(page);

  await page.getByRole('link', { name: 'CST em Gestão Comercial' }).first().click();
  await expect(
    page.getByRole('heading', { level: 1, name: 'CST em Gestão Comercial' }),
  ).toBeFocused();
  await expect(page.getByText('versão atual')).toBeVisible();
  await semViolacoesDeAcessibilidade(page);
  await semRolagemHorizontal(page);

  await page.getByRole('link', { name: /^Comparar com a anterior/ }).click();
  await expect(page.getByRole('heading', { level: 1, name: 'Comparar versões' })).toBeVisible();
  await expect(anuncio(page)).toHaveText(/^Comparação pronta: \d+% igual/);
  // Na tela, as palavras trocadas; para o leitor de tela, o que mudou
  await expect(page.locator('ins').filter({ hasText: '120' }).first()).toContainText('adicionado');
  await expect(page.locator('del').filter({ hasText: '80' }).first()).toContainText('removido');
  await semViolacoesDeAcessibilidade(page);
  await semRolagemHorizontal(page);
});

test('teclado: o primeiro Tab oferece pular para o conteúdo', async ({ page }) => {
  await page.goto('/documentos');
  await page.keyboard.press('Tab');
  await expect(page.getByRole('link', { name: 'Pular para o conteúdo' })).toBeFocused();
  await page.keyboard.press('Enter');
  await expect(page.locator('main')).toBeFocused();
});

test('visitante não vê Enviar nem Coletas e é levado ao login', async ({ page }) => {
  await page.goto('/');
  const menu = page.getByRole('navigation', { name: 'Principal' });
  await expect(menu.getByRole('link', { name: 'Entrar' })).toBeVisible();
  await expect(menu.getByRole('link', { name: 'Enviar' })).toHaveCount(0);
  await page.goto('/admin/coletas');
  await expect(page).toHaveURL(/\/entrar\?voltar=%2Fadmin%2Fcoletas/);
});
