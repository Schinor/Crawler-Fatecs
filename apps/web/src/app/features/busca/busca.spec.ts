import { TestBed } from '@angular/core/testing';
import { Router } from '@angular/router';
import { vi } from 'vitest';

import { Anuncio } from '../../core/anuncio';
import { configurar, responder } from '../../testes/configurar';
import { UNIDADES, versao } from '../../testes/dados';
import { Busca, POR_PAGINA } from './busca';

describe('Busca', () => {
  /** Monta a tela e responde /unidades. Quem chama responde /busca ou /ppcs antes do whenStable. */
  function montar(entradas: Record<string, string> = {}) {
    const http = configurar();
    const fixture = TestBed.createComponent(Busca);
    for (const [chave, valor] of Object.entries(entradas)) {
      fixture.componentRef.setInput(chave, valor);
    }
    fixture.detectChanges();
    responder(http, '/unidades', UNIDADES);
    return { http, fixture, el: fixture.nativeElement as HTMLElement };
  }

  const resultado = (n: number) => ({
    versao: versao({ sha256: String(n % 10).repeat(64), curso_nome: `Curso ${n}` }),
    relevancia: 1,
    trechos: [],
  });

  it('sem termo, lista os documentos (antiga tela Documentos), só os vigentes', async () => {
    const { http, fixture, el } = montar({ q: 'a' });
    responder(http, '/ppcs', [
      versao({ sha256: '1'.repeat(64), titulo: 'Atual', vigente: true, numero_versao: 2 }),
      versao({ sha256: '2'.repeat(64), titulo: 'Antiga', vigente: false, numero_versao: 1 }),
    ]);
    await fixture.whenStable();
    http.expectNone((r) => r.url === '/api/busca');
    const titulos = [...el.querySelectorAll('.resultado .discreto')].map((p) => p.textContent);
    expect(titulos).toEqual(['Atual']);
    expect(el.querySelector('.meta')?.textContent).toContain('Versão 2 · vigente');
    expect(el.querySelector('#resultados-titulo')?.textContent?.trim()).toBe('1 documento');
  });

  it('mostra os trechos com o termo destacado, como texto', async () => {
    const { http, fixture, el } = montar({ q: 'estagio' });
    const params = responder(http, '/busca', [
      {
        versao: versao({ curso_nome: 'CST em Alimentos' }),
        relevancia: 0.5,
        trechos: [
          { texto: 'O ', destaque: false },
          { texto: 'Estágio', destaque: true },
          { texto: ' é <b>obrigatório</b>', destaque: false },
        ],
      },
    ]);
    expect(params.get('q')).toBe('estagio');
    expect(params.get('vigentes')).toBe('true');
    expect(params.get('limite')).toBe(String(POR_PAGINA + 1));
    await fixture.whenStable();
    expect(el.textContent).toContain('1 resultado para “estagio”');
    expect(el.querySelector('mark')?.textContent).toBe('Estágio');
    expect(el.querySelector('.trecho')?.textContent).toBe('O Estágio é <b>obrigatório</b>');
    expect(el.querySelector('.trecho b')).toBeNull(); // A-8: nada de HTML vindo da API
    expect(el.querySelector('h3 a')?.getAttribute('href')).toBe(
      `/unidades/marilia/cursos/alimentos?versao=${'a'.repeat(64)}`,
    );
  });

  it('avisa o leitor de tela quantos resultados achou', async () => {
    const { http, fixture } = montar({ q: 'estagio' });
    responder(http, '/busca', [resultado(1)]);
    await fixture.whenStable();
    await new Promise((r) => setTimeout(r, 150));
    expect(TestBed.inject(Anuncio).mensagem()).toBe('1 resultado para “estagio”');
  });

  it('manda filtros, ordem e página para a API', async () => {
    const { http, fixture, el } = montar({
      q: 'tcc',
      tipo: 'ppc',
      unidade: 'pompeia',
      curso: 'big-data',
      versoes: 'todas',
      desde: '2026-01-01',
      ordem: 'recentes',
      pagina: '3',
    });
    const params = responder(http, '/busca', []);
    expect(Object.fromEntries(params.keys().map((k) => [k, params.get(k)]))).toEqual({
      q: 'tcc',
      tipo: 'ppc',
      unidade: 'pompeia',
      curso: 'big-data',
      vigentes: 'false',
      desde: '2026-01-01',
      ordem: 'recentes',
      limite: String(POR_PAGINA + 1),
      deslocamento: String(2 * POR_PAGINA),
    });
    await fixture.whenStable();
    expect(el.textContent).toContain('Nada encontrado');
  });

  it('pagina: há próxima quando a API devolve um a mais', async () => {
    const { http, fixture, el } = montar({ q: 'estagio' });
    responder(
      http,
      '/busca',
      Array.from({ length: POR_PAGINA + 1 }, (_, i) => resultado(i)),
    );
    await fixture.whenStable();
    expect(el.querySelectorAll('.resultado').length).toBe(POR_PAGINA);
    const [anterior, proxima] = [...el.querySelectorAll<HTMLButtonElement>('.paginacao button')];
    expect(anterior.disabled).toBe(true);
    expect(proxima.disabled).toBe(false);
    const navegar = vi.spyOn(TestBed.inject(Router), 'navigate').mockResolvedValue(true);
    proxima.click();
    expect(navegar).toHaveBeenCalledWith(
      [],
      expect.objectContaining({ queryParams: { pagina: 2 } }),
    );
  });

  it('trocar de unidade limpa o curso e volta para a página 1', async () => {
    const { http, fixture, el } = montar({ unidade: 'pompeia', curso: 'big-data' });
    responder(http, '/ppcs', []);
    await fixture.whenStable();
    const navegar = vi.spyOn(TestBed.inject(Router), 'navigate').mockResolvedValue(true);
    const select = el.querySelector<HTMLSelectElement>('aside select')!;
    select.value = 'marilia';
    select.dispatchEvent(new Event('change'));
    expect(navegar).toHaveBeenCalledWith(
      [],
      expect.objectContaining({ queryParams: { pagina: null, unidade: 'marilia', curso: null } }),
    );
  });

  it('leva o texto digitado para a URL depois de uma pausa', async () => {
    const { http, fixture, el } = montar();
    responder(http, '/ppcs', []);
    await fixture.whenStable();
    const navegar = vi.spyOn(TestBed.inject(Router), 'navigate').mockResolvedValue(true);
    const campo = el.querySelector<HTMLInputElement>('input[type=search]')!;
    campo.value = 'gestao';
    campo.dispatchEvent(new Event('input'));
    await fixture.whenStable();
    expect(navegar).not.toHaveBeenCalled(); // ainda dentro da pausa
    await new Promise((r) => setTimeout(r, 400));
    expect(navegar).toHaveBeenCalledWith(
      [],
      expect.objectContaining({ queryParams: { pagina: null, q: 'gestao' } }),
    );
  });
});
