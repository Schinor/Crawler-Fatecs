import { TestBed } from '@angular/core/testing';
import { Router } from '@angular/router';
import { vi } from 'vitest';

import { configurar, responder } from '../../testes/configurar';
import { UNIDADES, versao } from '../../testes/dados';
import { Curso, destacar } from './curso';

const URL = 'https://m.br/ementario.pdf';
const ATUAL = versao({
  sha256: '2'.repeat(64),
  tipo_documento: 'ementario',
  arquivo_url: URL,
  titulo: 'Ementário 2026',
  coletado_em: '2026-10-12T03:00:00Z',
  numero_versao: 2,
  vigente: true,
});
const ANTIGA = versao({
  sha256: '1'.repeat(64),
  tipo_documento: 'ementario',
  arquivo_url: URL,
  titulo: 'Ementário 2024',
  coletado_em: '2026-01-10T03:00:00Z',
  numero_versao: 1,
  vigente: false,
  so_arquivo_mudou: false,
});
const MATRIZ = versao({ sha256: '3'.repeat(64), titulo: 'Matriz A31', numero_versao: 1 });

describe('Curso (detalhe do documento)', () => {
  async function montar(versoes = [ATUAL, ANTIGA, MATRIZ], sha?: string) {
    const http = configurar();
    const fixture = TestBed.createComponent(Curso);
    fixture.componentRef.setInput('unidade', 'marilia');
    fixture.componentRef.setInput('curso', 'alimentos');
    if (sha) fixture.componentRef.setInput('versao', sha);
    fixture.detectChanges();
    responder(http, '/unidades', UNIDADES);
    const params = responder(http, '/ppcs', versoes);
    responder(http, '/avisos', []);
    responder(http, '/unidades/situacao', [
      {
        unidade: 'marilia',
        ultima_coleta: '2026-11-15T03:00:00Z',
        situacao: 'ok',
        cursos: [{ curso: 'alimentos', ultima_coleta: '2026-11-15T03:00:00Z', situacao: 'ok' }],
      },
    ]);
    // O texto da versão vigente é pedido depois que o documento é escolhido
    await new Promise((r) => setTimeout(r));
    fixture.detectChanges();
    http.match((r) => r.url.endsWith('/texto')).forEach((r) => r.flush('Texto do ementário'));
    await fixture.whenStable();
    return { http, fixture, params, el: fixture.nativeElement as HTMLElement };
  }

  it('mostra o documento da versão pedida, com texto e histórico numerado', async () => {
    const { el, params } = await montar(undefined, ATUAL.sha256);
    expect(params.get('curso')).toBe('alimentos');
    expect(el.querySelector('h1')?.textContent).toContain('CST em Alimentos');
    expect(el.querySelector('.introducao')?.textContent).toContain('2 versões registradas');
    const linhas = [...el.querySelectorAll<HTMLTableRowElement>('tbody tr')].map((tr) => [
      tr.cells[0].textContent?.trim(),
      tr.cells[3].textContent?.replace(/\s+/g, ' ').trim(),
    ]);
    expect(linhas).toEqual([
      ['2', 'Vigente'],
      ['1', 'Substituída'],
    ]);
    expect(el.querySelector('.texto-extraido')?.textContent).toBe('Texto do ementário');
    expect(el.querySelector('.metadados')?.textContent).toContain('15/11/2026');
  });

  it('com vários documentos, oferece o seletor e abre o PPC ou o primeiro tipo', async () => {
    const { el } = await montar();
    const opcoes = [...el.querySelectorAll('label.cartao option')].map((o) =>
      o.textContent?.trim(),
    );
    expect(opcoes.length).toBe(2);
    expect(el.querySelector('.introducao')?.textContent).toContain('Matriz curricular');
    expect(el.querySelectorAll('tbody tr').length).toBe(1);
  });

  it('compara a versão anterior com a vigente pelo formulário', async () => {
    const { el } = await montar(undefined, ANTIGA.sha256);
    const navegar = vi.spyOn(TestBed.inject(Router), 'navigate').mockResolvedValue(true);
    el.querySelector('.comparar-form')!.dispatchEvent(new Event('submit'));
    expect(navegar).toHaveBeenCalledWith(
      ['/unidades', 'marilia', 'cursos', 'alimentos', 'comparar'],
      { queryParams: { de: ANTIGA.sha256, para: ATUAL.sha256 } },
    );
  });

  it('sem documentos, convida a enviar', async () => {
    const { el } = await montar([]);
    expect(el.textContent).toContain('Nenhum documento deste curso foi coletado ainda');
  });

  it('destacar acha o termo sem acento e conta as ocorrências', () => {
    const { partes, total } = destacar('Estágio e estagio; ESTÁGIO.', 'estagio');
    expect(total).toBe(3);
    expect(partes.filter((p) => p.destaque).map((p) => p.texto)).toEqual([
      'Estágio',
      'estagio',
      'ESTÁGIO',
    ]);
    expect(destacar('abc', 'a').total).toBe(0); // termo curto demais não destaca
  });
});
