import { defineConfig, devices } from '@playwright/test';

/**
 * Testes de ponta a ponta (W7): a API de teste (`e2e/servidor.py`, SQLite e dados fixos) na 8001 e
 * o `ng serve` na 4300, para não brigar com o ambiente de desenvolvimento (8000 e 4200).
 * Cada execução sobe tudo do zero. Navegador: o Chromium do Playwright
 * (`npx playwright install chromium`) ou, com `PW_CANAL=chrome`, o Chrome instalado.
 */
const CI = !!process.env['CI'];
const canal = process.env['PW_CANAL'];

export default defineConfig({
  testDir: './e2e',
  testMatch: '**/*.e2e.ts',
  workers: 1, // os testes de envio mudam o banco; em série, o resultado não depende da ordem
  forbidOnly: CI,
  retries: CI ? 1 : 0,
  reporter: CI ? [['github'], ['html', { open: 'never' }]] : 'list',
  use: {
    baseURL: 'http://localhost:4300',
    locale: 'pt-BR',
    trace: 'retain-on-failure',
  },
  projects: [
    { name: 'computador', use: { ...devices['Desktop Chrome'], channel: canal } },
    {
      // A persona consulta no celular: as telas públicas também rodam em 375 px
      name: 'celular',
      testMatch: 'consulta.e2e.ts',
      use: { ...devices['Desktop Chrome'], channel: canal, viewport: { width: 375, height: 800 } },
    },
  ],
  webServer: [
    {
      command: 'uv run python e2e/servidor.py',
      url: 'http://127.0.0.1:8001/health',
      reuseExistingServer: false,
      timeout: 120_000,
    },
    {
      command: 'npx ng serve --port 4300 --proxy-config e2e/proxy.e2e.json',
      url: 'http://localhost:4300',
      reuseExistingServer: false,
      timeout: 180_000,
    },
  ],
});
