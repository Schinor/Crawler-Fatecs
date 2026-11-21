import { TestBed } from '@angular/core/testing';

import { configurar, responder } from '../../testes/configurar';
import { UNIDADES, versao } from '../../testes/dados';
import { Painel } from './painel';

describe('Painel', () => {
  it('mostra indicadores, mudanças recentes e a situação por unidade', async () => {
    const http = configurar();
    const fixture = TestBed.createComponent(Painel);
    fixture.detectChanges();
    const hoje = new Date().toISOString();
    responder(http, '/unidades', UNIDADES);
    responder(http, '/unidades/situacao', [
      { unidade: 'pompeia', ultima_coleta: '2026-11-15T03:00:00Z', situacao: 'falha', cursos: [] },
      { unidade: 'marilia', ultima_coleta: '2026-11-14T03:00:00Z', situacao: 'ok', cursos: [] },
    ]);
    responder(http, '/ppcs', [
      versao({ sha256: '1'.repeat(64), coletado_em: hoje, numero_versao: 2 }),
      versao({
        sha256: '2'.repeat(64),
        coletado_em: hoje,
        numero_versao: 3,
        so_arquivo_mudou: true,
      }),
      versao({ sha256: '3'.repeat(64), coletado_em: '2025-01-01T00:00:00Z', numero_versao: 1 }),
    ]);
    responder(http, '/avisos', []);
    await fixture.whenStable();
    const el = fixture.nativeElement as HTMLElement;

    const indicadores = [...el.querySelectorAll('.indicador')].map((d) =>
      [...d.children].map((c) => c.textContent?.trim()).join(' '),
    );
    expect(indicadores[0]).toContain('Unidades monitoradas 2');
    expect(indicadores[1]).toContain('Cursos com documentos 1');
    expect(indicadores[1]).toContain('de 3 cursos cadastrados');
    expect(indicadores[2]).toContain('Versões novas 1'); // PDF regerado com o mesmo texto não conta
    expect(indicadores[3]).toContain('15/11/2026');

    const mudancas = [...el.querySelectorAll('tbody tr .selo')].map((s) => s.textContent?.trim());
    expect(mudancas).toEqual(['Nova versão', 'Só o arquivo mudou', 'Primeira coleta']);
    const situacao = el.querySelector('.lista-situacao')?.textContent ?? '';
    expect(situacao).toContain('Falha');
    expect(situacao).toContain('Concluída');
  });
});
