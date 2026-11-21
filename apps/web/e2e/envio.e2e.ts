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
  await expect(page.locator('.selo', { hasText: 'Enviado manualmente' }).first()).toBeVisible();
  await expect(page.getByRole('heading', { name: /precisa de ação/ })).toHaveCount(0);

  // O admin vê, em Unidades e coletas, o registro com os erros
  const menu = page.getByRole('navigation', { name: 'Principal' });
  await menu.getByRole('link', { name: 'Unidades e coletas' }).click();
  await expect(
    page.getByRole('heading', { name: 'Resultado por curso na última coleta' }),
  ).toBeVisible();
  await expect(page.getByText('bloqueado pelo robots.txt')).toBeVisible();
  await semViolacoesDeAcessibilidade(page);

  await page.getByRole('button', { name: /^Sair da conta/ }).click();
  await expect(page.getByRole('link', { name: 'Entrar' })).toBeVisible();
  await expect(menu.getByRole('link', { name: 'Enviar documento' })).toHaveCount(0);
});

test('coordenador envia, mas não vê o registro detalhado das coletas', async ({ page }) => {
  await page.goto('/entrar');
  await entrar(page, 'coord@e2e.invalid');
  const menu = page.getByRole('navigation', { name: 'Principal' });
  await expect(menu.getByRole('link', { name: 'Enviar documento' })).toBeVisible();
  await page.goto('/unidades');
  await expect(page.getByRole('heading', { name: 'Unidades do Polo Regional 08' })).toBeVisible();
  await expect(
    page.getByRole('heading', { name: 'Resultado por curso na última coleta' }),
  ).toHaveCount(0);
});

test('senha errada mostra o erro e não entra', async ({ page }) => {
  await page.goto('/entrar');
  await page.getByLabel('E-mail').fill('admin@e2e.invalid');
  await page.getByLabel('Senha').fill('senha-errada');
  await page.getByRole('button', { name: 'Entrar' }).click();
  await expect(page.getByRole('alert')).toContainText('E-mail ou senha incorretos');
  await expect(page.getByLabel('Senha')).toHaveValue('');
});

test('admin pede "Coletar agora" e a unidade fica aguardando o worker', async ({ page }) => {
  await page.goto('/entrar');
  await entrar(page, 'admin@e2e.invalid');
  await expect(page).toHaveURL(/\/$/); // o login termina voltando ao painel
  await page
    .getByRole('navigation', { name: 'Principal' })
    .getByRole('link', { name: 'Unidades e coletas' })
    .click();
  const linha = page.getByRole('row', { name: /Fatec Shunji Nishimura/ });
  await linha.getByRole('button', { name: 'Coletar agora da Fatec Shunji Nishimura' }).click();
  await expect(page.locator('app-root > [role=status]')).toContainText(
    'Coleta de Fatec Shunji Nishimura pedida',
  );
  await expect(linha.getByText('Aguardando')).toBeVisible();
  await expect(linha.getByRole('button', { name: /Aguarde/ })).toBeDisabled();
  await expect(page.getByRole('button', { name: 'Coletar todas agora' })).toBeDisabled();
  const registro = page.getByRole('region', { name: 'Registro de execuções' });
  await expect(registro.getByText(/pedida pelo site por Admin E2E/)).toBeVisible();
  await expect(registro.getByText('Esperando o worker do crawler')).toBeVisible();
  await semViolacoesDeAcessibilidade(page);
  // O visitante também vê que a coleta foi pedida, sem saber por quem
  await page.getByRole('button', { name: /^Sair da conta/ }).click();
  await page.goto('/unidades');
  await expect(
    page.getByRole('row', { name: /Fatec Shunji Nishimura/ }).getByText('Aguardando'),
  ).toBeVisible();
  await expect(page.getByText('Admin E2E')).toHaveCount(0);
});

test('admin cria uma conta e a pessoa troca a senha temporária no primeiro acesso', async ({
  page,
}) => {
  await page.goto('/entrar');
  await entrar(page, 'admin@e2e.invalid');
  await expect(page).toHaveURL(/\/$/);
  const menu = page.getByRole('navigation', { name: 'Principal' });
  await menu.getByRole('link', { name: 'Usuários' }).click();
  await expect(page.getByRole('heading', { level: 1, name: 'Usuários' })).toBeFocused();
  await semViolacoesDeAcessibilidade(page);

  const formulario = page.getByRole('region', { name: 'Nova conta' });
  await formulario.getByLabel('Nome').fill('Coordenação Marília');
  await formulario.getByLabel('E-mail').fill('nova@e2e.invalid');
  await formulario.getByRole('combobox', { name: /^Unidade/ }).selectOption('marilia');
  await formulario.getByRole('button', { name: 'Criar conta' }).click();
  const aviso = page
    .getByRole('status')
    .filter({ hasText: 'Senha temporária de Coordenação Marília' });
  await expect(aviso).toBeFocused();
  const temporaria = (await aviso.locator('code').textContent())!.trim();
  expect(temporaria.length).toBeGreaterThanOrEqual(12);
  await expect(page.getByRole('row', { name: /Coordenação Marília/ })).toContainText(
    'Senha temporária',
  );
  await semViolacoesDeAcessibilidade(page);
  await page.getByRole('button', { name: /^Sair da conta/ }).click();

  // Primeiro acesso: a senha temporária leva direto à troca, e o envio fica para depois
  await page.goto('/enviar');
  await entrar(page, 'nova@e2e.invalid', temporaria);
  await expect(page).toHaveURL(/\/conta\/senha\?voltar=%2Fenviar/);
  await expect(page.getByText('Você entrou com uma senha temporária')).toBeVisible();
  await semViolacoesDeAcessibilidade(page);
  await page.getByLabel('Senha atual').fill(temporaria);
  await page.getByRole('textbox', { name: /^Senha nova/ }).fill('senha-definitiva-da-coordenacao');
  await page.getByLabel('Repita a senha nova').fill('senha-definitiva-da-coordenacao');
  await page.getByRole('button', { name: 'Trocar senha' }).click();
  await expect(page).toHaveURL(/\/enviar$/);
  await expect(page.getByLabel('Unidade')).toHaveValue('marilia');
  await expect(menu.getByRole('link', { name: 'Usuários' })).toHaveCount(0);
});

test('admin cadastra o curso sugerido pela coleta e ele aparece no site', async ({ page }) => {
  await page.goto('/entrar');
  await entrar(page, 'admin@e2e.invalid');
  await expect(page).toHaveURL(/\/$/);
  const menu = page.getByRole('navigation', { name: 'Principal' });
  await menu.getByRole('link', { name: 'Cadastro' }).click();
  const sugestoes = page.getByRole('region', { name: 'Encontrados no site e não cadastrados' });
  await expect(sugestoes).toContainText('Gestão da Produção Industrial');
  await semViolacoesDeAcessibilidade(page);

  await sugestoes.getByRole('button', { name: /^Cadastrar/ }).click();
  const formulario = page.getByRole('region', { name: /Novo curso em Fatec Marília/ });
  await expect(formulario.getByRole('textbox', { name: 'Nome' })).toHaveValue(
    'Gestão da Produção Industrial',
  );
  await formulario.getByRole('button', { name: 'Salvar' }).click();
  await expect(page.locator('app-root > [role=status]')).toContainText('entra na próxima coleta');
  await expect(sugestoes).toHaveCount(0);
  await semViolacoesDeAcessibilidade(page);

  // Público: o curso novo aparece na lista da unidade
  await page.getByRole('button', { name: /^Sair da conta/ }).click();
  await page.goto('/unidades');
  await expect(page.getByRole('link', { name: 'Gestão da Produção Industrial' })).toBeVisible();
});
