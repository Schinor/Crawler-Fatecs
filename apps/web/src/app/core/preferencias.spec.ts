import { TestBed } from '@angular/core/testing';

import { Preferencias } from './preferencias';

describe('Preferencias (barra de acessibilidade)', () => {
  beforeEach(() => {
    localStorage.clear();
    document.documentElement.removeAttribute('data-contraste');
    document.documentElement.style.removeProperty('--escala');
  });

  it('A+ e A− mudam a escala dentro dos limites e o alto contraste marca o html', () => {
    const p = TestBed.inject(Preferencias);
    p.aumentar();
    p.aumentar();
    TestBed.tick();
    expect(document.documentElement.style.getPropertyValue('--escala')).toBe('1.25');
    for (let i = 0; i < 10; i++) p.diminuir();
    expect(p.escala()).toBe(0.875);
    expect(p.podeDiminuir()).toBe(false);
    p.alternarContraste();
    TestBed.tick();
    expect(document.documentElement.getAttribute('data-contraste')).toBe('alto');
  });

  it('lembra a escolha neste navegador', () => {
    localStorage.setItem(
      'fatecorg:preferencias',
      JSON.stringify({ escala: 1.5, altoContraste: true }),
    );
    const p = TestBed.inject(Preferencias);
    expect(p.escala()).toBe(1.5);
    expect(p.altoContraste()).toBe(true);
    expect(p.podeAumentar()).toBe(false);
  });
});
