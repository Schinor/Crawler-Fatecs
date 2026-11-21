import { Component, Injector, afterNextRender, inject } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { NavigationEnd, Router, RouterLink, RouterLinkActive, RouterOutlet } from '@angular/router';
import { filter } from 'rxjs';

import { Anuncio } from './core/anuncio';
import { Auth } from './core/auth';
import { caminho, focarTitulo } from './core/foco';
import { Preferencias } from './core/preferencias';

@Component({
  imports: [RouterOutlet, RouterLink, RouterLinkActive],
  selector: 'app-root',
  templateUrl: './app.html',
})
export class App {
  protected readonly auth = inject(Auth);
  protected readonly anuncio = inject(Anuncio);
  protected readonly preferencias = inject(Preferencias);
  private readonly router = inject(Router);
  private readonly injector = inject(Injector);

  constructor() {
    void this.auth.restaurar();
    this.focarAoTrocarDePagina();
  }

  /** Foco no título da página nova; a primeira carga e a troca só de filtros ficam de fora. */
  private focarAoTrocarDePagina(): void {
    let anterior: string | null = null;
    this.router.events
      .pipe(
        filter((e): e is NavigationEnd => e instanceof NavigationEnd),
        takeUntilDestroyed(),
      )
      .subscribe((e) => {
        const atual = caminho(e.urlAfterRedirects);
        if (anterior !== null && atual !== anterior) {
          afterNextRender(() => focarTitulo(), { injector: this.injector });
        }
        anterior = atual;
      });
  }

  /**
   * Com `<base href="/">`, o "#conteudo" de uma página interna aponta para "/#conteudo" e o
   * navegador voltaria à página inicial. O foco vai direto para o conteúdo, sem navegar.
   */
  protected pularParaConteudo(evento: Event): void {
    evento.preventDefault();
    document.getElementById('conteudo')?.focus();
  }

  protected sair(): void {
    this.auth.sair().subscribe(() => void this.router.navigateByUrl('/'));
  }
}
