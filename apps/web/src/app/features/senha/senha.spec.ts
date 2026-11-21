import { TestBed } from '@angular/core/testing';
import { ActivatedRoute, Router, convertToParamMap } from '@angular/router';
import { vi } from 'vitest';

import { configurar } from '../../testes/configurar';
import { sessaoDeTeste } from '../../testes/dados';
import { Senha } from './senha';

describe('Senha', () => {
  function montar() {
    const http = configurar({
      provide: ActivatedRoute,
      useValue: { snapshot: { queryParamMap: convertToParamMap({ voltar: '/enviar' }) } },
    });
    const navegar = vi.spyOn(TestBed.inject(Router), 'navigateByUrl').mockResolvedValue(true);
    const fixture = TestBed.createComponent(Senha);
    fixture.detectChanges();
    const el = fixture.nativeElement as HTMLElement;
    const campos = [...el.querySelectorAll<HTMLInputElement>('input[type=password]')];
    const digitar = (atual: string, nova: string, confirmacao: string) => {
      [atual, nova, confirmacao].forEach((v, i) => {
        campos[i].value = v;
        campos[i].dispatchEvent(new Event('input'));
      });
      el.querySelector('form')!.dispatchEvent(new Event('submit'));
    };
    return { http, fixture, el, navegar, digitar };
  }

  it('confere tamanho e confirmação antes de chamar a API', async () => {
    const { http, fixture, el, digitar } = montar();
    digitar('temporaria', 'curta', 'curta');
    await fixture.whenStable();
    expect(el.querySelector('[role=alert]')?.textContent).toContain('de 12 a 128');
    digitar('temporaria', 'senha-nova-bem-longa', 'outra-coisa-qualquer');
    await fixture.whenStable();
    expect(el.querySelector('[role=alert]')?.textContent).toContain('não é igual');
    http.expectNone('/api/auth/senha');
  });

  it('troca, renova a sessão e volta para a página pedida', async () => {
    const { http, fixture, navegar, digitar } = montar();
    digitar('temporaria', 'senha-nova-bem-longa', 'senha-nova-bem-longa');
    const req = http.expectOne('/api/auth/senha');
    expect(req.request.body).toEqual({
      senha_atual: 'temporaria',
      senha_nova: 'senha-nova-bem-longa',
    });
    req.flush(null, { status: 204, statusText: 'No Content' });
    http.expectOne('/api/auth/refresh').flush(sessaoDeTeste());
    await fixture.whenStable();
    expect(navegar).toHaveBeenCalledWith('/enviar');
  });

  it('senha atual errada mostra o erro da API e limpa o campo', async () => {
    const { http, fixture, el, digitar } = montar();
    digitar('errada', 'senha-nova-bem-longa', 'senha-nova-bem-longa');
    http
      .expectOne('/api/auth/senha')
      .flush({ detail: 'a senha atual não confere' }, { status: 400, statusText: 'Bad Request' });
    await fixture.whenStable();
    expect(el.querySelector('[role=alert]')?.textContent).toContain('A senha atual não confere');
    expect(el.querySelector<HTMLInputElement>('input[type=password]')!.value).toBe('');
  });
});
