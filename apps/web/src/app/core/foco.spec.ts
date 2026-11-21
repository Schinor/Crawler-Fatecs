import { Component } from '@angular/core';
import { TestBed } from '@angular/core/testing';
import { Router, provideRouter } from '@angular/router';
import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';

import { App } from '../app';
import { Anuncio } from './anuncio';
import { caminho, focarTitulo } from './foco';

@Component({ template: '<h1>Página A</h1>' })
class PaginaA {}

@Component({ template: '<h1>Página B</h1><input id="campo" />' })
class PaginaB {}

describe('foco e anúncios', () => {
  it('caminho ignora query e fragmento', () => {
    expect(caminho('/busca?q=x#y')).toBe('/busca');
  });

  it('focarTitulo foca o h1 do main, tornando-o focável', () => {
    const raiz = document.createElement('div');
    raiz.innerHTML = '<main><h1>Título</h1></main>';
    document.body.append(raiz);
    focarTitulo(raiz);
    expect(document.activeElement?.textContent).toBe('Título');
    expect(document.activeElement?.getAttribute('tabindex')).toBe('-1');
    raiz.remove();
  });

  it('ao trocar de página o foco vai para o título; mudar só a query não mexe no foco', async () => {
    TestBed.configureTestingModule({
      providers: [
        provideHttpClient(),
        provideHttpClientTesting(),
        provideRouter([
          { path: '', component: PaginaA },
          { path: 'b', component: PaginaB },
        ]),
      ],
    });
    const fixture = TestBed.createComponent(App);
    document.body.append(fixture.nativeElement);
    TestBed.inject(HttpTestingController).expectOne('/api/auth/refresh').flush(null, {
      status: 204,
      statusText: 'No Content',
    });
    const router = TestBed.inject(Router);
    await router.navigateByUrl('/');
    await fixture.whenStable();
    expect(document.activeElement?.textContent).not.toBe('Página A'); // a 1ª carga não rouba o foco

    await router.navigateByUrl('/b');
    await fixture.whenStable();
    expect(document.activeElement?.textContent).toBe('Página B');

    const campo = (fixture.nativeElement as HTMLElement).querySelector<HTMLInputElement>('#campo')!;
    campo.focus();
    await router.navigateByUrl('/b?q=teste');
    await fixture.whenStable();
    expect(document.activeElement).toBe(campo);
    fixture.nativeElement.remove();
  });

  it('o anúncio limpa e repete a mesma frase', async () => {
    const anuncio = new Anuncio();
    anuncio.dizer('3 documentos');
    expect(anuncio.mensagem()).toBe('');
    await new Promise((r) => setTimeout(r, 150));
    expect(anuncio.mensagem()).toBe('3 documentos');
    anuncio.dizer('3 documentos');
    expect(anuncio.mensagem()).toBe('');
  });
});
