import { computed, signal } from '@angular/core';
import { TestBed } from '@angular/core/testing';

import { Coleta } from '../../api/tipos';
import { Anuncio } from '../../core/anuncio';
import { Auth } from '../../core/auth';
import { configurar, responder } from '../../testes/configurar';
import { UNIDADES, aviso, versao } from '../../testes/dados';
import { Unidades, porCurso } from './unidades';

const SITUACAO = [
  {
    unidade: 'pompeia',
    ultima_coleta: '2026-11-15T03:00:00Z',
    situacao: 'atencao',
    cursos: [
      {
        curso: 'sistemas-inteligentes',
        ultima_coleta: '2026-11-15T03:00:00Z',
        situacao: 'atencao',
      },
      { curso: 'big-data', ultima_coleta: '2026-11-15T03:00:00Z', situacao: 'ok' },
    ],
  },
  {
    unidade: 'marilia',
    ultima_coleta: null,
    situacao: 'sem_coleta',
    cursos: [{ curso: 'alimentos', ultima_coleta: null, situacao: 'sem_coleta' }],
  },
];

function coleta(parcial: Partial<Coleta>): Coleta {
  return {
    unidade_slug: 'pompeia',
    curso_slug: 'big-data',
    curso_nome: 'CST em Big Data',
    iniciada_em: '2026-11-15T03:00:00Z',
    status: 'sem_mudanca',
    detalhe: {},
    ...parcial,
  };
}

describe('Unidades e coletas', () => {
  async function montar(admin = false, coletas: Coleta[] = []) {
    const http = configurar({
      provide: Auth,
      useValue: { ehAdmin: computed(signal(admin)) },
    });
    const fixture = TestBed.createComponent(Unidades);
    fixture.detectChanges();
    responder(http, '/unidades', UNIDADES);
    responder(http, '/unidades/situacao', SITUACAO);
    responder(http, '/ppcs', [versao({ unidade: 'pompeia', curso: 'big-data' })]);
    responder(http, '/avisos', [aviso()]);
    if (admin) responder(http, '/coletas', coletas);
    else http.expectNone('/api/coletas');
    await fixture.whenStable();
    return { el: fixture.nativeElement as HTMLElement, fixture };
  }

  it('mostra a situação pública de cada unidade, sem os erros', async () => {
    const { el } = await montar();
    const linhas = [...el.querySelectorAll('section:first-of-type tbody tr')].map((tr) =>
      tr.textContent?.replace(/\s+/g, ' ').trim(),
    );
    expect(linhas[0]).toContain('Google Sites');
    expect(linhas[0]).toContain('1 de 2');
    expect(linhas[0]).toContain('Requer atenção');
    expect(linhas[1]).toContain('Sem coleta');
    expect(el.textContent).not.toContain('Registro da última coleta');
  });

  it('lista os cursos com link, documentos e o selo de ação', async () => {
    const { el } = await montar();
    const link = el.querySelector<HTMLAnchorElement>('.lista-cursos a');
    expect(link?.getAttribute('href')).toBe('/unidades/pompeia/cursos/sistemas-inteligentes');
    expect(el.querySelector('.lista-cursos')?.textContent).toContain('Precisa de ação');
  });

  it('o admin vê o registro com os erros, como texto, e filtra', async () => {
    const { el, fixture } = await montar(true, [
      coleta({ status: 'novo_ppc' }),
      coleta({ status: 'sem_mudanca' }),
      coleta({
        curso_slug: 'sistemas-inteligentes',
        curso_nome: 'CST em Sistemas Inteligentes',
        status: 'erro_drive',
        detalhe: { erro: 'bloqueado pelo robots.txt <b>' },
      }),
    ]);
    const registro = [...el.querySelectorAll('section')].at(-1)!;
    expect(registro.querySelectorAll('tbody tr').length).toBe(2);
    expect(registro.textContent).toContain('bloqueado pelo robots.txt <b>');
    expect(registro.querySelector('tbody b')).toBeNull();
    const select = registro.querySelector<HTMLSelectElement>('select')!;
    select.value = 'problemas';
    select.dispatchEvent(new Event('change'));
    await fixture.whenStable();
    expect(registro.querySelectorAll('tbody tr').length).toBe(1);
    await new Promise((r) => setTimeout(r, 150));
    expect(TestBed.inject(Anuncio).mensagem()).toBe('1 curso exibido');
  });

  it('porCurso soma os resultados e marca a falha na página inicial', () => {
    const [curso, home] = porCurso([
      coleta({ status: 'sem_mudanca' }),
      coleta({ status: 'sem_mudanca' }),
      coleta({ curso_slug: '-', curso_nome: '-', status: 'erro_http' }),
    ]);
    expect(curso.situacoes).toEqual([
      { status: 'sem_mudanca', rotulo: 'Sem mudança', ok: true, quantidade: 2 },
    ]);
    expect(home.nome).toBe('Página inicial da unidade');
    expect(home.comProblema).toBe(true);
  });
});
