import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';

import { App } from './app';
import { sessaoDeTeste } from './testes/dados';
import { Perfil } from './api/tipos';

describe('App', () => {
  async function montar(perfil?: Perfil) {
    TestBed.configureTestingModule({
      providers: [provideHttpClient(), provideHttpClientTesting(), provideRouter([])],
    });
    const fixture = TestBed.createComponent(App);
    const req = TestBed.inject(HttpTestingController).expectOne('/api/auth/refresh');
    if (perfil) {
      req.flush(sessaoDeTeste({ perfil }));
    } else {
      req.flush(null, { status: 204, statusText: 'No Content' });
    }
    await fixture.whenStable();
    const el = fixture.nativeElement as HTMLElement;
    const itens = [...el.querySelectorAll('nav a')].map((a) => a.textContent?.trim());
    return { el, itens };
  }

  it('visitante vê o menu público, Entrar no topo e o link para pular ao conteúdo', async () => {
    const { el, itens } = await montar();
    expect(itens).toEqual(['Painel', 'Buscar PPCs', 'Unidades e coletas']);
    expect(el.querySelector('.conta a')?.textContent?.trim()).toBe('Entrar');
    expect(el.querySelector('a.pular')?.getAttribute('href')).toBe('#conteudo');
    expect(el.querySelector('.marca-nome')?.textContent).toBe('FatecOrg');
  });

  it('quem pode enviar vê Enviar documento no menu e Sair no topo', async () => {
    const { el, itens } = await montar('coordenador');
    expect(itens).toEqual(['Painel', 'Buscar PPCs', 'Unidades e coletas', 'Enviar documento']);
    expect(el.querySelector('.conta button')?.getAttribute('aria-label')).toContain(
      'Pessoa de Teste',
    );
  });

  it('perfil consulta não vê Enviar documento', async () => {
    const { itens } = await montar('consulta');
    expect(itens).toEqual(['Painel', 'Buscar PPCs', 'Unidades e coletas']);
  });

  it('a barra de acessibilidade tem nome e estado para o leitor de tela', async () => {
    const { el } = await montar();
    const grupo = el.querySelector('[role=group][aria-label=Acessibilidade]')!;
    const botoes = [...grupo.querySelectorAll('button')];
    // O nome começa pelo texto visível (A+, A−), como pede a WCAG 2.5.3
    expect(botoes.map((b) => b.getAttribute('aria-label') ?? b.textContent?.trim())).toEqual([
      'A+ aumentar o tamanho da fonte',
      'A− diminuir o tamanho da fonte',
      'Alto contraste',
    ]);
    expect(botoes[2].getAttribute('aria-pressed')).toBe('false');
    botoes[2].click();
    TestBed.tick();
    expect(document.documentElement.getAttribute('data-contraste')).toBe('alto');
    botoes[2].click();
    TestBed.tick();
    expect(document.documentElement.hasAttribute('data-contraste')).toBe(false);
  });

  it('pular para o conteúdo foca o main sem sair da página', async () => {
    const { el } = await montar();
    document.body.append(el);
    const evento = new MouseEvent('click', { cancelable: true });
    el.querySelector('a.pular')!.dispatchEvent(evento);
    expect(evento.defaultPrevented).toBe(true);
    expect(document.activeElement?.id).toBe('conteudo');
    el.remove();
  });
});
