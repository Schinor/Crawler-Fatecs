import { computed, signal } from '@angular/core';
import { vi } from 'vitest';
import { TestBed } from '@angular/core/testing';

import { Coleta, Execucao } from '../../api/tipos';
import { Anuncio } from '../../core/anuncio';
import { Auth } from '../../core/auth';
import { configurar, responder } from '../../testes/configurar';
import { UNIDADES, aviso, versao } from '../../testes/dados';
import { INTERVALO_ATUALIZACAO, Unidades, porCurso } from './unidades';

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
  function execucao(parcial: Partial<Execucao>): Execucao {
    return {
      id: 1,
      origem: 'agendada',
      unidade_slug: null,
      pedida_por: null,
      pedida_em: '2026-11-15T03:00:00Z',
      iniciada_em: '2026-11-15T03:00:00Z',
      terminada_em: '2026-11-15T03:00:42Z',
      situacao: 'concluida',
      cursos_lidos: 6,
      versoes_novas: 1,
      falhas: 0,
      mensagem: null,
      ...parcial,
    };
  }

  async function montar(
    admin = false,
    coletas: Coleta[] = [],
    execucoes: Execucao[] = [],
    situacao: unknown = SITUACAO,
  ) {
    const http = configurar({
      provide: Auth,
      useValue: { ehAdmin: computed(signal(admin)) },
    });
    const fixture = TestBed.createComponent(Unidades);
    fixture.detectChanges();
    responder(http, '/unidades', UNIDADES);
    responder(http, '/unidades/situacao', situacao as typeof SITUACAO);
    responder(http, '/ppcs', [versao({ unidade: 'pompeia', curso: 'big-data' })]);
    responder(http, '/avisos', [aviso()]);
    if (admin) {
      responder(http, '/coletas', coletas);
      responder(http, '/coletas/execucoes', execucoes);
    } else {
      http.expectNone('/api/coletas');
      http.expectNone('/api/coletas/execucoes');
    }
    await fixture.whenStable();
    return { el: fixture.nativeElement as HTMLElement, fixture, http };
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
    expect(el.textContent).not.toContain('Resultado por curso');
    expect(el.textContent).not.toContain('Registro de execuções');
    expect(el.textContent).not.toContain('Coletar');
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
    expect(registro.querySelector('h2')?.textContent).toBe('Resultado por curso na última coleta');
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

  it('o admin pede a coleta de uma unidade e a tela anuncia', async () => {
    const { el, http, fixture } = await montar(true);
    const botoes = [...el.querySelectorAll<HTMLButtonElement>('tbody button')];
    expect(botoes.map((b) => b.textContent?.replace(/\s+/g, ' ').trim())).toEqual([
      'Coletar agora da Fatec Pompeia',
      'Coletar agora da Fatec Marília',
    ]);
    botoes[0].click();
    const req = http.expectOne((r) => r.method === 'POST' && r.url === '/api/coletas/execucoes');
    expect(req.request.body).toEqual({ unidade: 'pompeia' });
    req.flush(execucao({ situacao: 'pendente', origem: 'site' }), {
      status: 202,
      statusText: 'Accepted',
    });
    await new Promise((r) => setTimeout(r, 150));
    expect(TestBed.inject(Anuncio).mensagem()).toContain('Coleta de Fatec Pompeia pedida');
    http.match(() => true).forEach((r) => r.flush([])); // recarga depois do pedido
    await fixture.whenStable();
  });

  it('coletar todas manda corpo vazio e mostra o erro 409 da API', async () => {
    const { el, http, fixture } = await montar(true);
    el.querySelector<HTMLButtonElement>('.cabeca-pagina button')!.click();
    const req = http.expectOne((r) => r.method === 'POST' && r.url === '/api/coletas/execucoes');
    expect(req.request.body).toEqual({});
    req.flush(
      { detail: 'já há uma coleta pedida ou em andamento para isso' },
      { status: 409, statusText: 'Conflict' },
    );
    await fixture.whenStable();
    expect(el.querySelector('[role=alert]')?.textContent).toContain('Já há uma coleta pedida');
  });

  it('com coleta ativa: selo, botão desabilitado e atualização automática', async () => {
    vi.useFakeTimers({ toFake: ['setInterval', 'clearInterval'] });
    try {
      const ativa = SITUACAO.map((s) =>
        s.unidade === 'pompeia' ? { ...s, coleta_atual: 'em_andamento' } : s,
      );
      const { el, http } = await montar(true, [], [execucao({ situacao: 'em_andamento' })], ativa);
      expect(el.querySelector('tbody tr')?.textContent).toContain('Em andamento');
      const botao = el.querySelector<HTMLButtonElement>('tbody button')!;
      expect(botao.disabled).toBe(true);
      expect(botao.textContent).toContain('Aguarde');
      expect(el.querySelector<HTMLButtonElement>('.cabeca-pagina button')!.disabled).toBe(true);
      vi.advanceTimersByTime(INTERVALO_ATUALIZACAO);
      TestBed.tick(); // a recarga dos recursos sai na próxima detecção de mudanças
      await Promise.resolve();
      expect(http.match((r) => r.url === '/api/unidades/situacao').length).toBe(1);
      expect(http.match((r) => r.url === '/api/coletas/execucoes').length).toBe(1);
    } finally {
      vi.useRealTimers();
    }
  });

  it('o registro de execuções resume cada rodada e filtra as falhas', async () => {
    const { el, fixture } = await montar(
      true,
      [],
      [
        execucao({ id: 2, origem: 'site', unidade_slug: 'pompeia', pedida_por: 'Admin' }),
        execucao({
          id: 1,
          situacao: 'falha',
          versoes_novas: 0,
          mensagem: 'nenhuma página respondeu',
        }),
      ],
    );
    const itens = () =>
      [...el.querySelectorAll('.execucoes li')].map((li) =>
        li.textContent?.replace(/\s+/g, ' ').trim(),
      );
    expect(itens()[0]).toContain('Fatec Pompeia · pedida pelo site por Admin');
    expect(itens()[0]).toContain('6 cursos lidos · 1 versão nova · 42 s');
    expect(itens()[0]).toContain('Concluída');
    expect(itens()[1]).toContain('Todas as unidades · coleta agendada');
    expect(itens()[1]).toContain('nenhuma página respondeu');
    const select = [...el.querySelectorAll<HTMLSelectElement>('select')][0];
    select.value = 'falhas';
    select.dispatchEvent(new Event('change'));
    await fixture.whenStable();
    expect(itens().length).toBe(1);
  });
});
