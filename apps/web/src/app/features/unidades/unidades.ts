import { DatePipe } from '@angular/common';
import { httpResource } from '@angular/common/http';
import { Component, computed, effect, inject, signal } from '@angular/core';
import { RouterLink } from '@angular/router';

import { Api, mensagemDeErro } from '../../api/api';
import {
  Aviso,
  Coleta,
  Execucao,
  SituacaoUnidade,
  StatusColeta,
  Unidade,
  Versao,
} from '../../api/tipos';
import { Anuncio } from '../../core/anuncio';
import { Auth } from '../../core/auth';
import { AvisosBanner } from '../../shared/avisos-banner';
import {
  ORIGENS_EXECUCAO,
  SITUACOES,
  SITUACOES_EXECUCAO,
  rotuloPlataforma,
  situacaoExibida,
} from '../../shared/formatos';

const ROTULOS: Record<StatusColeta, string> = {
  novo_ppc: 'Documento novo',
  sem_mudanca: 'Sem mudança',
  sem_ppc: 'Documento não encontrado',
  erro_http: 'Erro ao ler o site',
  erro_drive: 'Bloqueado no Drive',
  nao_pdf: 'Formato não aceito',
};
const OK: readonly StatusColeta[] = ['novo_ppc', 'sem_mudanca'];

export interface CursoColetado {
  chave: string;
  unidade: string;
  curso: string;
  nome: string;
  iniciadaEm: string;
  situacoes: { status: StatusColeta; rotulo: string; ok: boolean; quantidade: number }[];
  erros: string[];
  comProblema: boolean;
  novo: boolean;
}

/** Junta os resultados da última rodada em uma linha por curso (registro do admin). */
export function porCurso(coletas: readonly Coleta[]): CursoColetado[] {
  const grupos = new Map<string, Coleta[]>();
  for (const c of coletas) {
    const chave = `${c.unidade_slug}/${c.curso_slug}`;
    grupos.set(chave, [...(grupos.get(chave) ?? []), c]);
  }
  return [...grupos].map(([chave, lista]) => {
    const contagem = new Map<StatusColeta, number>();
    lista.forEach((c) => contagem.set(c.status, (contagem.get(c.status) ?? 0) + 1));
    const situacoes = [...contagem].map(([status, quantidade]) => ({
      status,
      rotulo: ROTULOS[status] ?? status,
      ok: OK.includes(status),
      quantidade,
    }));
    const erros = lista.map((c) => c.detalhe?.['erro']).filter((e) => typeof e === 'string');
    return {
      chave,
      unidade: lista[0].unidade_slug,
      curso: lista[0].curso_slug,
      nome: lista[0].curso_slug === '-' ? 'Página inicial da unidade' : lista[0].curso_nome,
      iniciadaEm: lista[0].iniciada_em,
      situacoes,
      erros: [...new Set(erros as string[])],
      comProblema: situacoes.some((s) => !s.ok),
      novo: contagem.has('novo_ppc'),
    };
  });
}

type Filtro = 'todas' | 'problemas' | 'novas';
type FiltroExecucao = 'todas' | 'falhas' | 'novas';

/** Enquanto houver coleta pedida ou rodando, a tela se atualiza sozinha. */
export const INTERVALO_ATUALIZACAO = 5000;

/** Unidades e coletas: a situação pública de cada unidade e, para o admin, o registro detalhado. */
@Component({
  selector: 'app-unidades',
  imports: [DatePipe, RouterLink, AvisosBanner],
  templateUrl: './unidades.html',
})
export class Unidades {
  private readonly api = inject(Api);
  private readonly anuncio = inject(Anuncio);
  protected readonly auth = inject(Auth);

  protected readonly unidades = httpResource<Unidade[]>(() => this.api.url('/unidades'), {
    defaultValue: [],
  });
  protected readonly situacao = httpResource<SituacaoUnidade[]>(
    () => this.api.url('/unidades/situacao'),
    { defaultValue: [] },
  );
  protected readonly versoes = httpResource<Versao[]>(
    () => ({ url: this.api.url('/ppcs'), params: { limite: 200 } }),
    { defaultValue: [] },
  );
  protected readonly avisos = httpResource<Aviso[]>(() => this.api.url('/avisos'), {
    defaultValue: [],
  });
  /** Erros detalhados: só o admin do polo pede (a API recusa os outros). */
  protected readonly coletas = httpResource<Coleta[]>(
    () => (this.auth.ehAdmin() ? this.api.url('/coletas') : undefined),
    { defaultValue: [] },
  );

  /** Registro das rodadas: também só para o admin do polo. */
  protected readonly execucoes = httpResource<Execucao[]>(
    () => (this.auth.ehAdmin() ? this.api.url('/coletas/execucoes') : undefined),
    { defaultValue: [] },
  );

  protected readonly situacoes = SITUACOES;
  protected readonly situacoesExecucao = SITUACOES_EXECUCAO;
  protected readonly origens = ORIGENS_EXECUCAO;
  protected readonly situacaoExibida = situacaoExibida;
  protected readonly plataforma = rotuloPlataforma;
  protected readonly filtro = signal<Filtro>('todas');
  protected readonly filtroExecucao = signal<FiltroExecucao>('todas');
  protected readonly pedindo = signal<string | null>(null); // slug, ou 'todas'
  protected readonly erroPedido = signal<string | null>(null);

  protected readonly coletaAtiva = computed(() =>
    this.situacao.value().some((s) => s.coleta_atual),
  );
  protected readonly execucoesVisiveis = computed(() => {
    const f = this.filtroExecucao();
    return this.execucoes
      .value()
      .filter(
        (e) => f === 'todas' || (f === 'falhas' ? e.situacao === 'falha' : e.versoes_novas > 0),
      );
  });

  constructor() {
    effect((aoLimpar) => {
      if (!this.coletaAtiva()) return;
      const id = setInterval(() => this.recarregar(), INTERVALO_ATUALIZACAO);
      aoLimpar(() => clearInterval(id));
    });
  }

  private recarregar(): void {
    this.situacao.reload();
    this.versoes.reload();
    this.avisos.reload();
    if (this.auth.ehAdmin()) {
      this.execucoes.reload();
      this.coletas.reload();
    }
  }

  protected coletar(unidade?: Unidade): void {
    this.erroPedido.set(null);
    this.pedindo.set(unidade?.slug ?? 'todas');
    this.api.pedirColeta(unidade?.slug).subscribe({
      next: () => {
        this.pedindo.set(null);
        this.anuncio.dizer(
          `Coleta ${unidade ? 'de ' + unidade.nome : 'de todas as unidades'} pedida. ` +
            'O crawler começa em instantes.',
        );
        this.recarregar();
      },
      error: (e: unknown) => {
        this.pedindo.set(null);
        this.erroPedido.set(mensagemDeErro(e));
      },
    });
  }

  protected nomeUnidade(slug: string | null | undefined): string {
    if (!slug) return 'Todas as unidades';
    return this.unidades.value().find((u) => u.slug === slug)?.nome ?? slug;
  }

  protected duracao(e: Execucao): string | null {
    if (!e.iniciada_em || !e.terminada_em) return null;
    const s = Math.round((Date.parse(e.terminada_em) - Date.parse(e.iniciada_em)) / 1000);
    return s < 60 ? `${s} s` : `${Math.floor(s / 60)} min ${s % 60} s`;
  }

  protected filtrarExecucoes(evento: Event): void {
    this.filtroExecucao.set((evento.target as HTMLSelectElement).value as FiltroExecucao);
    const n = this.execucoesVisiveis().length;
    this.anuncio.dizer(`${n} ${n === 1 ? 'execução exibida' : 'execuções exibidas'}`);
  }

  protected readonly erro = computed(() => {
    const e =
      this.unidades.error() ?? this.situacao.error() ?? this.versoes.error() ?? this.avisos.error();
    return e ? mensagemDeErro(e) : null;
  });
  protected readonly porUnidade = computed(
    () => new Map(this.situacao.value().map((s) => [s.unidade, s])),
  );
  /** Quantos documentos cada `unidade/curso` tem e se precisa de ação (aviso aberto). */
  protected readonly resumos = computed(() => {
    const mapa = new Map<string, { documentos: number; avisos: number }>();
    const pegar = (chave: string) => {
      let r = mapa.get(chave);
      if (!r) mapa.set(chave, (r = { documentos: 0, avisos: 0 }));
      return r;
    };
    for (const v of this.versoes.value()) pegar(`${v.unidade}/${v.curso}`).documentos++;
    for (const a of this.avisos.value()) pegar(`${a.unidade_slug}/${a.curso_slug}`).avisos++;
    return mapa;
  });

  protected registro = computed(() => porCurso(this.coletas.value()));
  protected visiveis = computed(() => {
    const f = this.filtro();
    return this.registro().filter(
      (c) => f === 'todas' || (f === 'problemas' ? c.comProblema : c.novo),
    );
  });

  protected resumo(unidade: string, curso: string) {
    return this.resumos().get(`${unidade}/${curso}`) ?? { documentos: 0, avisos: 0 };
  }

  protected cursosComDocumento(u: Unidade): number {
    return u.cursos.filter((c) => this.resumo(u.slug, c.slug).documentos > 0).length;
  }

  protected situacaoDoCurso(unidade: string, curso: string) {
    return this.porUnidade()
      .get(unidade)
      ?.cursos.find((c) => c.curso === curso);
  }

  /** Leva ao cartão da unidade (o "#" sozinho voltaria à página inicial por causa do <base>). */
  protected ir(slug: string): void {
    const alvo = document.getElementById(`unidade-${slug}`);
    alvo?.scrollIntoView();
    alvo?.focus();
  }

  protected filtrar(evento: Event): void {
    this.filtro.set((evento.target as HTMLSelectElement).value as Filtro);
    const n = this.visiveis().length;
    this.anuncio.dizer(`${n} ${n === 1 ? 'curso exibido' : 'cursos exibidos'}`);
  }
}
