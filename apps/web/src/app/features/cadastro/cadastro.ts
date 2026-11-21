import { httpResource } from '@angular/common/http';
import { Component, ElementRef, computed, inject, signal, viewChild } from '@angular/core';
import { FormControl, FormGroup, ReactiveFormsModule } from '@angular/forms';
import { Observable } from 'rxjs';

import { Api, mensagemDeErro } from '../../api/api';
import { CursoSeed, Plataforma, SugestaoCurso, Unidade } from '../../api/tipos';
import { Anuncio } from '../../core/anuncio';
import { rotuloPlataforma } from '../../shared/formatos';

export const PLATAFORMAS: Plataforma[] = ['wordpress', 'google_sites', 'generico'];

type Modo =
  | { tipo: 'unidade-nova' }
  | { tipo: 'unidade'; unidade: Unidade }
  | { tipo: 'curso-novo'; unidade: Unidade }
  | { tipo: 'curso'; unidade: Unidade; curso: CursoSeed };

/**
 * Cadastro de unidades e cursos (admin do polo). Desde 22/11/2026 o banco é a fonte do catálogo:
 * o crawler visita o que está aqui. Cursos que o site lista e não estão cadastrados aparecem como
 * sugestões, vindas da coleta.
 */
@Component({
  selector: 'app-cadastro',
  imports: [ReactiveFormsModule],
  templateUrl: './cadastro.html',
})
export class Cadastro {
  private readonly api = inject(Api);
  private readonly anuncio = inject(Anuncio);
  protected readonly plataformas = PLATAFORMAS;
  protected readonly rotuloPlataforma = rotuloPlataforma;

  protected readonly unidades = httpResource<Unidade[]>(() => this.api.url('/cadastro'), {
    defaultValue: [],
  });
  protected readonly sugestoes = httpResource<SugestaoCurso[]>(
    () => this.api.url('/cadastro/sugestoes'),
    { defaultValue: [] },
  );

  protected readonly modo = signal<Modo>({ tipo: 'unidade-nova' });
  protected readonly form = new FormGroup({
    slug: new FormControl('', { nonNullable: true }),
    nome: new FormControl('', { nonNullable: true }),
    cidade: new FormControl('', { nonNullable: true }),
    url: new FormControl('', { nonNullable: true }),
    plataforma: new FormControl<Plataforma>('wordpress', { nonNullable: true }),
  });
  protected readonly enviando = signal(false);
  protected readonly erro = signal<string | null>(null);
  protected readonly tentou = signal(false);

  protected readonly nomes = computed(
    () => new Map(this.unidades.value().map((u) => [u.slug, u.nome])),
  );
  protected readonly titulo = computed(() => {
    const m = this.modo();
    if (m.tipo === 'unidade-nova') return 'Nova unidade';
    if (m.tipo === 'unidade') return `Editar ${m.unidade.nome}`;
    if (m.tipo === 'curso-novo') return `Novo curso em ${m.unidade.nome}`;
    return `Editar ${m.curso.nome}`;
  });

  private readonly campoNome = viewChild<ElementRef<HTMLInputElement>>('campoNome');

  private abrir(modo: Modo, valores: Partial<ReturnType<typeof this.form.getRawValue>>): void {
    this.modo.set(modo);
    this.erro.set(null);
    this.tentou.set(false);
    this.form.reset({
      slug: '',
      nome: '',
      cidade: '',
      url: '',
      plataforma: 'wordpress',
      ...valores,
    });
    queueMicrotask(() => this.campoNome()?.nativeElement.focus());
  }

  protected novaUnidade(): void {
    this.abrir({ tipo: 'unidade-nova' }, {});
  }

  protected editarUnidade(u: Unidade): void {
    this.abrir(
      { tipo: 'unidade', unidade: u },
      {
        nome: u.nome,
        cidade: u.cidade,
        url: u.site_url,
        plataforma: u.plataforma,
      },
    );
  }

  protected novoCurso(u: Unidade, sugestao?: SugestaoCurso): void {
    this.abrir(
      { tipo: 'curso-novo', unidade: u },
      {
        nome: sugestao?.nome ?? '',
        url: sugestao?.url ?? '',
      },
    );
  }

  protected editarCurso(u: Unidade, c: CursoSeed): void {
    this.abrir({ tipo: 'curso', unidade: u, curso: c }, { nome: c.nome, url: c.url });
  }

  protected problema(): string | null {
    const { slug, nome, cidade, url } = this.form.getRawValue();
    const tipo = this.modo().tipo;
    if (tipo === 'unidade-nova' && !/^[a-z0-9][a-z0-9-]{0,63}$/.test(slug)) {
      return 'O identificador usa só letras minúsculas, números e hífen (ex.: garca).';
    }
    if (nome.trim().length < 2) return 'Digite o nome.';
    if ((tipo === 'unidade-nova' || tipo === 'unidade') && cidade.trim().length < 2) {
      return 'Digite a cidade.';
    }
    if (!/^https?:\/\/\S+\.\S+/.test(url)) return 'Digite um endereço que comece com https://.';
    return null;
  }

  protected salvar(): void {
    this.tentou.set(true);
    this.erro.set(null);
    if (this.problema() || this.enviando()) return;
    const { slug, nome, cidade, url, plataforma } = this.form.getRawValue();
    const m = this.modo();
    let pedido: Observable<unknown>;
    let feito: string;
    if (m.tipo === 'unidade-nova') {
      pedido = this.api.criarUnidade({ slug, nome, cidade, site_url: url, plataforma });
      feito = `Unidade ${nome} cadastrada. Na próxima coleta, os cursos do site viram sugestões.`;
    } else if (m.tipo === 'unidade') {
      pedido = this.api.mudarUnidade(m.unidade.slug, { nome, cidade, site_url: url, plataforma });
      feito = `Unidade ${nome} atualizada.`;
    } else if (m.tipo === 'curso-novo') {
      pedido = this.api.criarCurso(m.unidade.slug, { nome, url });
      feito = `Curso ${nome} cadastrado. Ele entra na próxima coleta.`;
    } else {
      pedido = this.api.mudarCurso(m.unidade.slug, m.curso.slug, { nome, url });
      feito = `Curso ${nome} atualizado.`;
    }
    this.enviando.set(true);
    pedido.subscribe({
      next: () => {
        this.enviando.set(false);
        this.anuncio.dizer(feito);
        this.novaUnidade();
        this.recarregar();
      },
      error: (e: unknown) => {
        this.enviando.set(false);
        this.erro.set(mensagemDeErro(e));
      },
    });
  }

  protected alternarUnidade(u: Unidade): void {
    if (u.ativa && !confirm(`Desativar ${u.nome}? Ela sai da coleta e do site; o histórico fica.`))
      return;
    this.executar(
      this.api.mudarUnidade(u.slug, { ativa: !u.ativa }),
      `${u.nome} ${u.ativa ? 'desativada' : 'reativada'}.`,
    );
  }

  protected alternarCurso(u: Unidade, c: CursoSeed): void {
    this.executar(
      this.api.mudarCurso(u.slug, c.slug, { ativo: !c.ativo }),
      `${c.nome} ${c.ativo ? 'desativado: sai da coleta' : 'reativado'}.`,
    );
  }

  protected cadastrarSugestao(s: SugestaoCurso): void {
    const unidade = this.unidades.value().find((u) => u.slug === s.unidade_slug);
    if (unidade) this.novoCurso(unidade, s);
  }

  protected ignorar(s: SugestaoCurso): void {
    this.executar(this.api.ignorarSugestao(s.id), `Sugestão ${s.nome} ignorada.`);
  }

  private executar(pedido: Observable<unknown>, feito: string): void {
    this.erro.set(null);
    pedido.subscribe({
      next: () => {
        this.anuncio.dizer(feito);
        this.recarregar();
      },
      error: (e: unknown) => this.erro.set(mensagemDeErro(e)),
    });
  }

  private recarregar(): void {
    this.unidades.reload();
    this.sugestoes.reload();
  }
}
