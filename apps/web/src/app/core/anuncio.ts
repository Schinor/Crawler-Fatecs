import { Injectable, signal } from '@angular/core';

/**
 * Região viva única (no `app.html`) para avisar o leitor de tela do que mudou sem trocar de página:
 * resultado da busca, comparação pronta, filtro aplicado. Ela existe desde a carga da página, que
 * é o que faz o leitor de tela perceber a mudança; uma região criada junto com o texto costuma ser
 * ignorada.
 */
@Injectable({ providedIn: 'root' })
export class Anuncio {
  readonly mensagem = signal('');
  private pendente?: ReturnType<typeof setTimeout>;

  dizer(texto: string): void {
    // Limpa antes: a mesma frase duas vezes seguidas também precisa ser lida
    clearTimeout(this.pendente);
    this.mensagem.set('');
    this.pendente = setTimeout(() => this.mensagem.set(texto), 100);
  }
}
