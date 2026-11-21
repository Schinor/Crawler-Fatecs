import { expect, test } from '@playwright/test';

import { anuncio, semRolagemHorizontal, semViolacoesDeAcessibilidade } from './apoio';

test('painel → busca → documento → comparar, sem login', async ({ page }) => {
  await page.goto('/');
  await expect(
    page.getByRole('heading', { level: 1, name: 'PPCs das Fatecs, sempre na versão mais recente' }),
  ).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Situação por unidade' })).toBeVisible();
  await semViolacoesDeAcessibilidade(page);
  await semRolagemHorizontal(page);

  await page
    .getByRole('navigation', { name: 'Principal' })
    .getByRole('link', { name: 'Buscar PPCs' })
    .click();
  // Trocou de página: o foco vai para o título, e o leitor de tela percebe a página nova
  await expect(page.getByRole('heading', { level: 1, name: 'Buscar PPCs' })).toBeFocused();

  // Sem acento e em minúsculas: acha "Estágio supervisionado obrigatório" (só a vigente, por padrão)
  await page
    .getByRole('searchbox', { name: 'Termo de busca' })
    .fill('estagio supervisionado obrigatorio');
  await expect(anuncio(page)).toHaveText('1 resultado para “estagio supervisionado obrigatorio”');
  await expect(page.locator('mark').first()).toBeVisible();
  await expect(page.locator('.meta').first()).toContainText('Versão 2 · vigente');
  await semViolacoesDeAcessibilidade(page);
  await semRolagemHorizontal(page);

  // Todas as versões: aparece também a substituída
  await page.getByRole('radio', { name: 'Todas as versões' }).check();
  await expect(anuncio(page)).toHaveText('2 resultados para “estagio supervisionado obrigatorio”');

  await page.getByRole('link', { name: 'CST em Gestão Comercial' }).first().click();
  await expect(
    page.getByRole('heading', { level: 1, name: 'CST em Gestão Comercial' }),
  ).toBeFocused();
  await expect(page.getByRole('heading', { name: 'Histórico de versões' })).toBeVisible();
  await page.getByRole('searchbox', { name: 'Buscar neste documento' }).fill('estagio');
  await expect(anuncio(page)).toHaveText(/\d+ ocorrências? de “estagio” neste documento/);
  await semViolacoesDeAcessibilidade(page);
  await semRolagemHorizontal(page);

  await page.getByRole('button', { name: 'Comparar', exact: true }).click();
  await expect(page.getByRole('heading', { level: 1, name: 'Comparar versões' })).toBeVisible();
  await expect(anuncio(page)).toHaveText(/^Comparação pronta: \d+% igual/);
  // Na tela, as palavras trocadas; para o leitor de tela, o que mudou
  await expect(page.locator('ins').filter({ hasText: '120' }).first()).toContainText('adicionado');
  await expect(page.locator('del').filter({ hasText: '80' }).first()).toContainText('removido');
  await semViolacoesDeAcessibilidade(page);
  await semRolagemHorizontal(page);
});

test('alto contraste e fonte ampliada continuam acessíveis', async ({ page }) => {
  await page.goto('/');
  const contraste = page.getByRole('button', { name: 'Alto contraste' });
  await contraste.click();
  await expect(contraste).toHaveAttribute('aria-pressed', 'true');
  await page.getByRole('button', { name: 'aumentar o tamanho da fonte' }).click();
  await page.getByRole('button', { name: 'aumentar o tamanho da fonte' }).click();
  await semViolacoesDeAcessibilidade(page);
  await semRolagemHorizontal(page);
  // A escolha vale nas outras páginas e depois de recarregar
  await page.goto('/unidades');
  await expect(page.locator('html')).toHaveAttribute('data-contraste', 'alto');
  await semViolacoesDeAcessibilidade(page);
  await semRolagemHorizontal(page);
  await page.goto('/busca?q=estagio');
  await expect(page.locator('.resultado').first()).toBeVisible();
  await semViolacoesDeAcessibilidade(page);
  await semRolagemHorizontal(page);
});

test('teclado: pular para o conteúdo não sai da página', async ({ page }) => {
  await page.goto('/busca');
  await page.keyboard.press('Tab');
  await expect(page.getByRole('link', { name: 'Pular para o conteúdo' })).toBeFocused();
  await page.keyboard.press('Enter');
  await expect(page.locator('main')).toBeFocused();
  await expect(page).toHaveURL(/\/busca$/);
});

test('visitante vê a situação das coletas, mas não os erros, e o envio pede login', async ({
  page,
}) => {
  await page.goto('/unidades');
  await expect(page.getByRole('heading', { name: 'Unidades do Polo Regional 08' })).toBeVisible();
  await expect(page.getByText('Requer atenção').first()).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Registro da última coleta' })).toHaveCount(0);
  await expect(page.getByText('robots.txt')).toHaveCount(0);
  await semViolacoesDeAcessibilidade(page);
  await semRolagemHorizontal(page);

  const menu = page.getByRole('navigation', { name: 'Principal' });
  await expect(menu.getByRole('link', { name: 'Enviar documento' })).toHaveCount(0);
  await page.goto('/enviar');
  await expect(page).toHaveURL(/\/entrar\?voltar=%2Fenviar/);
  // Endereços antigos continuam funcionando
  await page.goto('/documentos');
  await expect(page).toHaveURL(/\/busca$/);
});
