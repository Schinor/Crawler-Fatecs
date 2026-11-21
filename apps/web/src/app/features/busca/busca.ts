import { DatePipe } from '@angular/common';
import { httpResource } from '@angular/common/http';
import {
  Component,
  ElementRef,
  OnInit,
  computed,
  effect,
  inject,
  input,
  signal,
  viewChild,
} from '@angular/core';
import { takeUntilDestroyed, toObservable } from '@angular/core/rxjs-interop';
import { Router, RouterLink } from '@angular/router';
import { debounceTime, distinctUntilChanged } from 'rxjs';

import { Api, mensagemDeErro } from '../../api/api';
import { ResultadoBusca, TIPOS_DOCUMENTO, TrechoBusca, Unidade, Versao } from '../../api/tipos';
import { Anuncio } from '../../core/anuncio';
import { RotuloTipoPipe } from '../../shared/formatos';

const MINIMO = 2; // a API exige ao menos 2 caracteres
export const POR_PAGINA = 10;

type Ordem = 'relevancia' | 'recentes' | 'unidade';

interface Item {
  versao: Versao;
  trechos: TrechoBusca[];
}

/**
 * Buscar PPCs: com termo, busca no texto (full-text em português, sem acento); sem termo, lista
 * todos os documentos com os mesmos filtros (era a antiga tela "Documentos"). Consulta, filtros,
 * ordem e página ficam na URL, então dá para compartilhar o link de uma busca.
 */
@Component({
  selector: 'app-busca',
  imports: [DatePipe, RouterLink, RotuloTipoPipe],
  templateUrl: './busca.html',
})
export class Busca implements OnInit {
  /** Vêm da query string (withComponentInputBinding). */
  readonly q = input<string>();
  readonly unidade = input<string>();
  readonly curso = input<string>();
  readonly tipo = input<string>();
  readonly versoes = input<string>(); // 'todas' ou só as vigentes (padrão)
  readonly desde = input<string>(); // AAAA-MM-DD
  readonly ordem = input<string>();
  readonly pagina = input<string>();

  private readonly router = inject(Router);
  protected readonly api = inject(Api);
  protected readonly tipos = TIPOS_DOCUMENTO;

  /** O que está no campo; vai para a URL 300 ms depois da última tecla. */
  protected readonly digitado = signal('');

  protected readonly unidades = httpResource<Unidade[]>(() => this.api.url('/unidades'), {
    defaultValue: [],
  });

  protected readonly consulta = computed(() => (this.q() ?? '').trim());
  protected readonly comTermo = computed(() => this.consulta().length >= MINIMO);
  protected readonly soVigentes = computed(() => this.versoes() !== 'todas');
  protected readonly ordemAtual = computed<Ordem>(() => {
    const o = this.ordem();
    if (o === 'recentes' || o === 'unidade') return o;
    return this.comTermo() ? 'relevancia' : 'recentes';
  });
  protected readonly paginaAtual = computed(() => Math.max(1, Number(this.pagina()) || 1));
  protected readonly cursos = computed(() => {
    const lista = this.unidades.value().filter((u) => !this.unidade() || u.slug === this.unidade());
    return lista.flatMap((u) => u.cursos.map((c) => ({ ...c, unidade: u.slug })));
  });

  /** Com termo: a API busca e pagina (pede um a mais para saber se há próxima página). */
  protected readonly resultados = httpResource<ResultadoBusca[]>(
    () => {
      if (!this.comTermo()) return undefined;
      const params: Record<string, string> = {
        q: this.consulta(),
        ordem: this.ordemAtual(),
        limite: String(POR_PAGINA + 1),
        deslocamento: String((this.paginaAtual() - 1) * POR_PAGINA),
        vigentes: String(this.soVigentes()),
      };
      for (const chave of ['unidade', 'curso', 'tipo', 'desde'] as const) {
        const valor = this[chave]();
        if (valor) params[chave] = valor;
      }
      return { url: this.api.url('/busca'), params };
    },
    { defaultValue: [] },
  );

  /** Sem termo: todos os documentos (até 200), filtrados e paginados aqui. */
  protected readonly todas = httpResource<Versao[]>(
    () => {
      if (this.comTermo()) return undefined;
      const params: Record<string, string> = { limite: '200' };
      if (this.unidade()) params['unidade'] = this.unidade()!;
      if (this.curso()) params['curso'] = this.curso()!;
      return { url: this.api.url('/ppcs'), params };
    },
    { defaultValue: [] },
  );

  private readonly listados = computed<Versao[]>(() => {
    const desde = this.desde();
    const nomes = this.nomesUnidades();
    const lista = this.todas
      .value()
      .filter((v) => !this.tipo() || v.tipo_documento === this.tipo())
      .filter((v) => !this.soVigentes() || v.vigente !== false)
      .filter((v) => !desde || v.coletado_em.slice(0, 10) >= desde);
    if (this.ordemAtual() === 'unidade') {
      return [...lista].sort(
        (a, b) =>
          (nomes.get(a.unidade) ?? '').localeCompare(nomes.get(b.unidade) ?? '') ||
          a.curso_nome.localeCompare(b.curso_nome),
      );
    }
    return lista; // a API já devolve da mais recente para a mais antiga
  });

  protected readonly itens = computed<Item[]>(() => {
    if (this.comTermo()) {
      return this.resultados
        .value()
        .slice(0, POR_PAGINA)
        .map((r) => ({ versao: r.versao, trechos: r.trechos }));
    }
    const inicio = (this.paginaAtual() - 1) * POR_PAGINA;
    return this.listados()
      .slice(inicio, inicio + POR_PAGINA)
      .map((versao) => ({ versao, trechos: [] }));
  });
  protected readonly temMais = computed(() =>
    this.comTermo()
      ? this.resultados.value().length > POR_PAGINA
      : this.listados().length > this.paginaAtual() * POR_PAGINA,
  );
  protected readonly carregando = computed(() =>
    this.comTermo() ? this.resultados.isLoading() : this.todas.isLoading(),
  );

  protected readonly nomesUnidades = computed(
    () => new Map(this.unidades.value().map((u) => [u.slug, u.nome])),
  );
  protected readonly erro = computed(() => {
    const e = this.comTermo() ? this.resultados.error() : this.todas.error();
    return e ? mensagemDeErro(e) : null;
  });

  /** Frase do cabeçalho dos resultados, também lida pelo leitor de tela. */
  protected readonly resumo = computed(() => {
    if (this.carregando() || this.erro()) return null;
    const n = this.itens().length;
    const pagina = this.paginaAtual();
    if (!this.comTermo()) {
      const total = this.listados().length;
      return (
        `${total} ${total === 1 ? 'documento' : 'documentos'}` +
        (pagina > 1 ? `, página ${pagina}` : '')
      );
    }
    if (pagina === 1 && !this.temMais()) {
      return `${n} ${n === 1 ? 'resultado' : 'resultados'} para “${this.consulta()}”`;
    }
    return `Resultados para “${this.consulta()}”, página ${pagina}`;
  });

  private readonly tituloResultados = viewChild<ElementRef<HTMLElement>>('tituloResultados');
  private focarResultados = false;

  constructor() {
    const anuncio = inject(Anuncio);
    effect(() => {
      const texto = this.resumo();
      if (texto) anuncio.dizer(texto);
    });
    // Trocou de página: o foco vai para o começo da lista nova
    effect(() => {
      const titulo = this.tituloResultados();
      if (titulo && this.focarResultados && !this.carregando()) {
        this.focarResultados = false;
        titulo.nativeElement.focus();
      }
    });
    toObservable(this.digitado)
      .pipe(debounceTime(300), distinctUntilChanged(), takeUntilDestroyed())
      .subscribe((texto) => {
        if (texto.trim() !== this.consulta()) this.atualizar({ q: texto.trim() || null });
      });
  }

  ngOnInit(): void {
    this.digitado.set(this.q() ?? '');
  }

  protected valor(evento: Event): string {
    return (evento.target as HTMLInputElement | HTMLSelectElement).value;
  }

  protected buscarAgora(): void {
    this.atualizar({ q: this.digitado().trim() || null });
  }

  /** Mudar consulta ou filtro volta para a página 1. */
  protected atualizar(params: Record<string, string | null>): void {
    void this.router.navigate([], {
      queryParams: { pagina: null, ...params },
      queryParamsHandling: 'merge',
      replaceUrl: true,
    });
  }

  protected filtro(chave: string, evento: Event): void {
    const valor = this.valor(evento) || null;
    // Trocar de unidade invalida o curso escolhido
    this.atualizar(chave === 'unidade' ? { unidade: valor, curso: null } : { [chave]: valor });
  }

  protected limparFiltros(): void {
    this.atualizar({
      unidade: null,
      curso: null,
      tipo: null,
      versoes: null,
      desde: null,
      ordem: null,
    });
  }

  protected irPara(pagina: number): void {
    this.focarResultados = true;
    void this.router.navigate([], {
      queryParams: { pagina: pagina > 1 ? pagina : null },
      queryParamsHandling: 'merge',
    });
  }
}
