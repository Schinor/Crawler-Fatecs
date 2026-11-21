import { DOCUMENT } from '@angular/common';
import { Injectable, effect, inject, signal } from '@angular/core';

const ESCALAS = [0.875, 1, 1.125, 1.25, 1.5];
const CHAVE = 'fatecorg:preferencias';

interface Salvas {
  escala?: number;
  altoContraste?: boolean;
}

/**
 * Barra de acessibilidade do cabeçalho: tamanho da fonte (A+ e A−) e alto contraste. Fica salvo
 * só neste navegador; se o armazenamento estiver bloqueado, vale até fechar a página.
 */
@Injectable({ providedIn: 'root' })
export class Preferencias {
  private readonly raiz = inject(DOCUMENT).documentElement;
  private readonly salvas = ler();

  readonly escala = signal(
    ESCALAS.includes(this.salvas.escala ?? 1) ? (this.salvas.escala ?? 1) : 1,
  );
  readonly altoContraste = signal(this.salvas.altoContraste ?? false);
  readonly podeAumentar = () => this.escala() < ESCALAS[ESCALAS.length - 1];
  readonly podeDiminuir = () => this.escala() > ESCALAS[0];

  constructor() {
    effect(() => {
      this.raiz.style.setProperty('--escala', String(this.escala()));
      if (this.altoContraste()) {
        this.raiz.setAttribute('data-contraste', 'alto');
      } else {
        this.raiz.removeAttribute('data-contraste');
      }
      gravar({ escala: this.escala(), altoContraste: this.altoContraste() });
    });
  }

  aumentar(): void {
    const i = ESCALAS.indexOf(this.escala());
    this.escala.set(ESCALAS[Math.min(i + 1, ESCALAS.length - 1)]);
  }

  diminuir(): void {
    const i = ESCALAS.indexOf(this.escala());
    this.escala.set(ESCALAS[Math.max(i - 1, 0)]);
  }

  alternarContraste(): void {
    this.altoContraste.update((v) => !v);
  }
}

function ler(): Salvas {
  try {
    return JSON.parse(localStorage.getItem(CHAVE) ?? '{}') as Salvas;
  } catch {
    return {};
  }
}

function gravar(valor: Salvas): void {
  try {
    localStorage.setItem(CHAVE, JSON.stringify(valor));
  } catch {
    // navegação privada ou armazenamento bloqueado: a preferência vale só nesta visita
  }
}
