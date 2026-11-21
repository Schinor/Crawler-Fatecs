import { HttpClient, HttpErrorResponse } from '@angular/common/http';
import { Injectable, InjectionToken, inject } from '@angular/core';
import { Observable } from 'rxjs';

import {
  ContaComSenha,
  CursoSeed,
  Execucao,
  Perfil,
  Plataforma,
  TipoDocumento,
  Unidade,
  Usuario,
  Versao,
} from './tipos';

/**
 * Endereço da API. No desenvolvimento, o `ng serve` repassa `/api` para o uvicorn
 * (proxy.conf.json); em produção, o proxy reverso faz o mesmo. Assim não há CORS.
 */
export const API_URL = new InjectionToken<string>('API_URL', { factory: () => '/api' });

export interface Envio {
  unidade: string;
  curso: string;
  tipo_documento: TipoDocumento;
  titulo: string;
  arquivo: File;
}

@Injectable({ providedIn: 'root' })
export class Api {
  private readonly http = inject(HttpClient);
  private readonly base = inject(API_URL);

  /** Caminho da API (`/ppcs`) ou link devolvido por ela (`links.arquivo`) → URL completa. */
  url(caminho: string): string {
    return `${this.base}${caminho}`;
  }

  /** "Coletar agora" (admin do polo). Sem unidade, todas. Quem coleta é o worker do crawler. */
  pedirColeta(unidade?: string): Observable<Execucao> {
    return this.http.post<Execucao>(this.url('/coletas/execucoes'), unidade ? { unidade } : {});
  }

  /** Contas (admin do polo): a senha temporária só vem nesta resposta. */
  criarConta(dados: {
    email: string;
    nome: string;
    perfil: Perfil;
    unidade: string | null;
  }): Observable<ContaComSenha> {
    return this.http.post<ContaComSenha>(this.url('/usuarios'), dados);
  }

  mudarConta(
    id: number,
    dados: Partial<{ nome: string; perfil: Perfil; unidade: string | null; ativo: boolean }>,
  ): Observable<Usuario> {
    return this.http.patch<Usuario>(this.url(`/usuarios/${id}`), dados);
  }

  redefinirSenha(id: number): Observable<ContaComSenha> {
    return this.http.post<ContaComSenha>(this.url(`/usuarios/${id}/senha`), null);
  }

  /** A própria pessoa troca a senha. */
  trocarSenha(senhaAtual: string, senhaNova: string): Observable<void> {
    return this.http.post<void>(this.url('/auth/senha'), {
      senha_atual: senhaAtual,
      senha_nova: senhaNova,
    });
  }

  /** Cadastro de unidades e cursos (admin do polo). O crawler lê o catálogo do banco. */
  criarUnidade(dados: {
    slug: string;
    nome: string;
    cidade: string;
    site_url: string;
    plataforma: Plataforma;
  }): Observable<Unidade> {
    return this.http.post<Unidade>(this.url('/cadastro/unidades'), dados);
  }

  mudarUnidade(
    slug: string,
    dados: Partial<{
      nome: string;
      cidade: string;
      site_url: string;
      plataforma: Plataforma;
      ativa: boolean;
    }>,
  ): Observable<Unidade> {
    return this.http.patch<Unidade>(this.url(`/cadastro/unidades/${slug}`), dados);
  }

  criarCurso(unidade: string, dados: { nome: string; url: string }): Observable<CursoSeed> {
    return this.http.post<CursoSeed>(this.url(`/cadastro/unidades/${unidade}/cursos`), dados);
  }

  mudarCurso(
    unidade: string,
    curso: string,
    dados: Partial<{ nome: string; url: string; ativo: boolean }>,
  ): Observable<CursoSeed> {
    return this.http.patch<CursoSeed>(
      this.url(`/cadastro/unidades/${unidade}/cursos/${curso}`),
      dados,
    );
  }

  ignorarSugestao(id: number): Observable<void> {
    return this.http.post<void>(this.url(`/cadastro/sugestoes/${id}/ignorar`), null);
  }

  /** Upload manual. O interceptor de autenticação acrescenta o token da sessão. */
  enviar(envio: Envio): Observable<Versao> {
    const corpo = new FormData();
    corpo.set('unidade', envio.unidade);
    corpo.set('curso', envio.curso);
    corpo.set('tipo_documento', envio.tipo_documento);
    corpo.set('titulo', envio.titulo);
    corpo.set('arquivo', envio.arquivo, envio.arquivo.name);
    return this.http.post<Versao>(this.url('/ppcs'), corpo);
  }
}

/** Mensagem para a pessoa a partir de um erro HTTP (a API responde `{"detail": "..."}`). */
export function mensagemDeErro(erro: unknown): string {
  if (!(erro instanceof HttpErrorResponse)) {
    return 'Algo deu errado. Tente de novo.';
  }
  if (erro.status === 0) {
    return 'Não foi possível falar com a API. Ela está rodando?';
  }
  const detalhe: unknown = erro.error?.detail;
  if (typeof detalhe === 'string') {
    return detalhe.charAt(0).toUpperCase() + detalhe.slice(1) + '.';
  }
  if (erro.status === 422) {
    return 'Dados inválidos. Confira os campos.';
  }
  return `A API respondeu com erro ${erro.status}.`;
}
