import { DatePipe } from '@angular/common';
import { httpResource } from '@angular/common/http';
import { Component, computed, effect, inject, input, signal } from '@angular/core';
import { Router, RouterLink } from '@angular/router';

import { Api, mensagemDeErro } from '../../api/api';
import { Aviso, SituacaoUnidade, Unidade, Versao } from '../../api/tipos';
import { Anuncio } from '../../core/anuncio';
import { AvisosBanner } from '../../shared/avisos-banner';
import {
  Documento,
  RotuloTipoPipe,
  SITUACOES,
  TamanhoPipe,
  agruparPorTipo,
  rotuloOrigem,
  rotuloPlataforma,
  rotuloTipo,
} from '../../shared/formatos';

export interface Parte {
  texto: string;
  destaque: boolean;
}

function semAcento(texto: string): string {
  return texto
    .normalize('NFD')
    .replace(/\p{Diacritic}/gu, '')
    .toLowerCase();
}

/** Divide o texto nas ocorrências do termo (sem acento, sem maiúsculas), para o <mark>. */
export function destacar(texto: string, termo: string): { partes: Parte[]; total: number } {
  const alvo = semAcento(termo.trim());
  if (alvo.length < 2) return { partes: [{ texto, destaque: false }], total: 0 };
  let normal = semAcento(texto);
  // Raro (ligaduras): as posições deixam de bater; aí só ignora maiúsculas
  if (normal.length !== texto.length) normal = texto.toLowerCase();
  const partes: Parte[] = [];
  let pos = 0;
  let total = 0;
  for (let i = normal.indexOf(alvo); i !== -1; i = normal.indexOf(alvo, i + alvo.length)) {
    if (i > pos) partes.push({ texto: texto.slice(pos, i), destaque: false });
    partes.push({ texto: texto.slice(i, i + alvo.length), destaque: true });
    pos = i + alvo.length;
    total++;
  }
  if (pos < texto.length) partes.push({ texto: texto.slice(pos), destaque: false });
  return { partes, total };
}

interface DocumentoDoCurso extends Documento {
  tipo: Versao['tipo_documento'];
}

/**
 * Detalhe do documento de um curso: texto extraído, metadados da coleta e histórico de versões.
 * Um curso pode ter vários documentos (Marília publica uma matriz por grade): `?versao=<sha>`
 * escolhe o documento daquela versão; sem ela, o PPC (ou o primeiro documento).
 */
@Component({
  selector: 'app-curso',
  imports: [DatePipe, RouterLink, AvisosBanner, RotuloTipoPipe, TamanhoPipe],
  templateUrl: './curso.html',
})
export class Curso {
  /** Vêm da rota `unidades/:unidade/cursos/:curso` e da query (withComponentInputBinding). */
  readonly unidade = input.required<string>();
  readonly curso = input.required<string>();
  readonly versao = input<string>();

  protected readonly api = inject(Api);
  private readonly router = inject(Router);

  protected readonly unidades = httpResource<Unidade[]>(() => this.api.url('/unidades'), {
    defaultValue: [],
  });
  protected readonly versoes = httpResource<Versao[]>(
    () => ({
      url: this.api.url('/ppcs'),
      params: { unidade: this.unidade(), curso: this.curso(), limite: 200 },
    }),
    { defaultValue: [] },
  );
  protected readonly avisos = httpResource<Aviso[]>(
    () => ({
      url: this.api.url('/avisos'),
      params: { unidade: this.unidade(), curso: this.curso() },
    }),
    { defaultValue: [] },
  );
  private readonly situacao = httpResource<SituacaoUnidade[]>(
    () => this.api.url('/unidades/situacao'),
    { defaultValue: [] },
  );

  protected readonly situacoes = SITUACOES;
  protected readonly cadastro = computed(() => {
    const u = this.unidades.value().find((x) => x.slug === this.unidade());
    return { unidade: u, curso: u?.cursos.find((c) => c.slug === this.curso()) };
  });
  protected readonly verificacao = computed(() =>
    this.situacao
      .value()
      .find((s) => s.unidade === this.unidade())
      ?.cursos.find((c) => c.curso === this.curso()),
  );

  protected readonly documentos = computed<DocumentoDoCurso[]>(() =>
    agruparPorTipo(this.versoes.value()).flatMap((g) =>
      g.documentos.map((d) => ({ ...d, tipo: g.tipo })),
    ),
  );
  protected readonly documento = computed<DocumentoDoCurso | undefined>(() => {
    const docs = this.documentos();
    const sha = this.versao();
    return (sha && docs.find((d) => d.versoes.some((v) => v.sha256 === sha))) || docs[0];
  });
  protected readonly vigente = computed(() => this.documento()?.versoes[0]);
  protected readonly comparaveis = computed(
    () => this.documento()?.versoes.filter((v) => v.links.texto) ?? [],
  );

  protected readonly texto = httpResource.text(() => {
    const link = this.vigente()?.links.texto;
    return link ? this.api.url(link) : undefined;
  });
  protected readonly termo = signal('');
  protected readonly trechos = computed(() => destacar(this.texto.value() ?? '', this.termo()));

  protected readonly de = signal<string | null>(null);
  protected readonly para = signal<string | null>(null);

  protected readonly erro = computed(() => {
    const e = this.versoes.error() ?? this.unidades.error() ?? this.avisos.error();
    return e ? mensagemDeErro(e) : null;
  });

  constructor() {
    const anuncio = inject(Anuncio);
    effect(() => {
      const termo = this.termo().trim();
      if (termo.length < 2) return;
      const n = this.trechos().total;
      anuncio.dizer(`${n} ${n === 1 ? 'ocorrência' : 'ocorrências'} de “${termo}” neste documento`);
    });
  }

  protected fonte(): string {
    const u = this.cadastro().unidade;
    const v = this.vigente();
    return [u ? rotuloPlataforma(u.plataforma) : null, v ? rotuloOrigem(v.origem) : null]
      .filter(Boolean)
      .join(' · ');
  }

  protected rotuloDocumento(d: DocumentoDoCurso): string {
    const n = d.versoes.length;
    return `${rotuloTipo(d.tipo)} · ${d.versoes[0].titulo || 'sem título'} (${n} ${n === 1 ? 'versão' : 'versões'})`;
  }

  protected rotuloVersao(v: Versao): string {
    const data = new Date(v.coletado_em).toLocaleDateString('pt-BR');
    return `Versão ${v.numero_versao ?? '?'} · ${data}${v.vigente ? ' (vigente)' : ''}`;
  }

  protected escolherDocumento(evento: Event): void {
    const sha = (evento.target as HTMLSelectElement).value;
    this.de.set(null);
    this.para.set(null);
    void this.router.navigate([], { queryParams: { versao: sha }, replaceUrl: true });
  }

  protected valor(evento: Event): string {
    return (evento.target as HTMLSelectElement | HTMLInputElement).value;
  }

  protected comparar(): void {
    const lista = this.comparaveis();
    const de = this.de() ?? lista[1]?.sha256;
    const para = this.para() ?? lista[0]?.sha256;
    if (!de || !para) return;
    void this.router.navigate(['/unidades', this.unidade(), 'cursos', this.curso(), 'comparar'], {
      queryParams: { de, para },
    });
  }
}
