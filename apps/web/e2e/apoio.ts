import AxeBuilder from '@axe-core/playwright';
import { Page, expect } from '@playwright/test';

/** Mesmas regras da auditoria do W6: WCAG 2.0, 2.1 e 2.2 nível AA e boas práticas. */
const REGRAS = ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa', 'best-practice'];

export const SENHA = process.env['E2E_SENHA'] ?? 'senha-dos-testes-e2e';

export async function semViolacoesDeAcessibilidade(page: Page): Promise<void> {
  const resultado = await new AxeBuilder({ page }).withTags(REGRAS).analyze();
  const violacoes = resultado.violations.map(
    (v) => `${v.id} (${v.impact}): ${v.nodes.map((n) => n.target.join(' ')).join(', ')}`,
  );
  expect(violacoes).toEqual([]);
}

/** Nada pode exigir rolagem horizontal (a tela de 375 px é a do celular da persona). */
export async function semRolagemHorizontal(page: Page): Promise<void> {
  const larguras = await page.evaluate(() => ({
    pagina: document.documentElement.scrollWidth,
    janela: window.innerWidth,
  }));
  expect(larguras.pagina).toBeLessThanOrEqual(larguras.janela);
}

/** O que a região viva do `app.html` está dizendo ao leitor de tela. */
export function anuncio(page: Page) {
  return page.locator('app-root > [role=status]');
}

export async function entrar(page: Page, email: string, senha = SENHA): Promise<void> {
  await page.getByLabel('E-mail').fill(email);
  await page.getByLabel('Senha', { exact: true }).fill(senha);
  await page.getByRole('button', { name: 'Entrar' }).click();
}
