import { DatePipe } from '@angular/common';
import { httpResource } from '@angular/common/http';
import { Component, computed, inject } from '@angular/core';
import { RouterLink } from '@angular/router';

import { Api, mensagemDeErro } from '../../api/api';
import { Aviso, SituacaoUnidade, Unidade, Versao } from '../../api/tipos';
import { AvisosBanner } from '../../shared/avisos-banner';
import { mudanca, rotuloPlataforma, situacaoExibida } from '../../shared/formatos';

const DIA = 24 * 60 * 60 * 1000;

/** Página inicial: indicadores, mudanças recentes e a situação de cada unidade. */
@Component({
  selector: 'app-painel',
  imports: [DatePipe, RouterLink, AvisosBanner],
  templateUrl: './painel.html',
})
export class Painel {
  private readonly api = inject(Api);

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

  protected readonly situacaoExibida = situacaoExibida;
  protected readonly mudanca = mudanca;
  protected readonly plataforma = rotuloPlataforma;

  protected readonly carregando = computed(
    () => this.unidades.isLoading() || this.versoes.isLoading() || this.situacao.isLoading(),
  );
  protected readonly erro = computed(() => {
    const e =
      this.unidades.error() ?? this.versoes.error() ?? this.situacao.error() ?? this.avisos.error();
    return e ? mensagemDeErro(e) : null;
  });

  protected readonly totalCursos = computed(() =>
    this.unidades.value().reduce((n, u) => n + u.cursos.length, 0),
  );
  protected readonly cursosComDocumento = computed(
    () => new Set(this.versoes.value().map((v) => `${v.unidade}/${v.curso}`)).size,
  );
  /** Conteúdo novo nos últimos 30 dias (PDF regerado com o mesmo texto não conta). */
  protected readonly versoesNovas = computed(() => {
    const limite = Date.now() - 30 * DIA;
    return this.versoes
      .value()
      .filter((v) => !v.so_arquivo_mudou && new Date(v.coletado_em).getTime() >= limite).length;
  });
  protected readonly ultimaColeta = computed(() =>
    this.situacao
      .value()
      .map((s) => s.ultima_coleta)
      .filter((d): d is string => !!d)
      .sort()
      .at(-1),
  );
  protected readonly recentes = computed(() => this.versoes.value().slice(0, 5));
  protected readonly nomes = computed(() => new Map(this.unidades.value().map((u) => [u.slug, u])));
}
