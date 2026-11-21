import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { expect, test } from '@playwright/test';

import { entrar, semViolacoesDeAcessibilidade } from './apoio';

/** PDF de exemplo com um sufixo único: cada execução manda um arquivo novo (o mesmo daria 409). */
function pdfUnico(): Buffer {
  const base = readFileSync(join(__dirname, 'ppc-exemplo.pdf'));
  return Buffer.concat([base, Buffer.from(`\n% execução ${Date.now()}\n`)]);
}

test('aviso do Drive → login → envio → aviso fechado no histórico', async ({ page }) => {
  await page.goto('/unidades/pompeia/cursos/sistemas-inteligentes');
  await expect(page.getByRole('heading', { name: '1 documento precisa de ação' })).toBeVisible();
  await page
    .getByRole('link', { name: /^enviar o arquivo de CST em Sistemas Inteligentes/ })
    .click();

  // Sem login, a guarda leva ao /entrar e depois devolve ao formulário já preenchido
  await expect(page).toHaveURL(/\/entrar\?voltar=/);
  await semViolacoesDeAcessibilidade(page);
  await entrar(page, 'admin@e2e.invalid');
  await expect(page).toHaveURL(/\/enviar\?unidade=pompeia&curso=sistemas-inteligentes&tipo=ppc/);
  await expect(page.getByLabel('Curso')).toHaveValue('sistemas-inteligentes');
  await semViolacoesDeAcessibilidade(page);

  // O campo de arquivo aparece como botão para a acessibilidade; o seletor vai direto no input
  await page.locator('input[type=file]').setInputFiles({
    name: 'ppc-sistemas-inteligentes.pdf',
    mimeType: 'application/pdf',
    buffer: pdfUnico(),
  });
  await page.getByRole('button', { name: 'Enviar', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Documento recebido' })).toBeFocused();
  await semViolacoesDeAcessibilidade(page);

  await page.getByRole('link', { name: 'Ver o histórico do curso' }).click();
  await expect(page.getByText('Enviado manualmente')).toBeVisible();
  await expect(page.getByRole('heading', { name: /precisa de ação/ })).toHaveCount(0);

  const menu = page.getByRole('navigation', { name: 'Principal' });
  await menu.getByRole('link', { name: 'Coletas' }).click();
  await expect(page.getByText(/de \d+ cursos? com problema/)).toBeVisible();
  await semViolacoesDeAcessibilidade(page);

  await menu.getByRole('button', { name: /^Sair/ }).click();
  await expect(menu.getByRole('link', { name: 'Entrar' })).toBeVisible();
  await expect(menu.getByRole('link', { name: 'Coletas' })).toHaveCount(0);
});

test('coordenador envia, mas não abre o painel de coletas', async ({ page }) => {
  await page.goto('/entrar');
  await entrar(page, 'coord@e2e.invalid');
  const menu = page.getByRole('navigation', { name: 'Principal' });
  await expect(menu.getByRole('link', { name: 'Enviar' })).toBeVisible();
  await expect(menu.getByRole('link', { name: 'Coletas' })).toHaveCount(0);
  await page.goto('/admin/coletas');
  await expect(page.getByText('Esta conta não tem acesso à página que você pediu.')).toBeVisible();
});

test('senha errada mostra o erro e não entra', async ({ page }) => {
  await page.goto('/entrar');
  await page.getByLabel('E-mail').fill('admin@e2e.invalid');
  await page.getByLabel('Senha').fill('senha-errada');
  await page.getByRole('button', { name: 'Entrar' }).click();
  await expect(page.getByRole('alert')).toContainText('E-mail ou senha incorretos');
  await expect(page.getByLabel('Senha')).toHaveValue('');
});
