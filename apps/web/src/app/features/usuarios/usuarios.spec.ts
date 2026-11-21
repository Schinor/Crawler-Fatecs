import { computed, signal } from '@angular/core';
import { TestBed } from '@angular/core/testing';
import { vi } from 'vitest';

import { Usuario } from '../../api/tipos';
import { Auth } from '../../core/auth';
import { configurar, responder } from '../../testes/configurar';
import { UNIDADES, sessaoDeTeste } from '../../testes/dados';
import { Usuarios } from './usuarios';

const EU = sessaoDeTeste().usuario;
const COORD: Usuario = {
  ...EU,
  id: 2,
  nome: 'Coordenação Pompeia',
  email: 'coord@teste.invalid',
  perfil: 'coordenador',
  unidade_slug: 'pompeia',
  trocar_senha: true,
};

describe('Usuarios', () => {
  async function montar(contas: Usuario[] = [EU, COORD]) {
    const http = configurar({ provide: Auth, useValue: { usuario: computed(signal(EU)) } });
    const fixture = TestBed.createComponent(Usuarios);
    document.body.append(fixture.nativeElement);
    fixture.detectChanges();
    responder(http, '/usuarios', contas);
    responder(http, '/unidades', UNIDADES);
    await fixture.whenStable();
    const el = fixture.nativeElement as HTMLElement;
    const preencher = (seletor: string, valor: string) => {
      const campo = el.querySelector<HTMLInputElement | HTMLSelectElement>(seletor)!;
      campo.value = valor;
      campo.dispatchEvent(new Event(campo.tagName === 'SELECT' ? 'change' : 'input'));
    };
    return { http, fixture, el, preencher };
  }

  it('lista as contas com perfil, unidade e situação; não deixa desativar a si mesmo', async () => {
    const { el } = await montar();
    const linhas = [...el.querySelectorAll('tbody tr')].map((tr) =>
      tr.textContent?.replace(/\s+/g, ' ').trim(),
    );
    expect(linhas[0]).toContain('(você)');
    expect(linhas[0]).not.toContain('Desativar');
    expect(linhas[1]).toContain('Coordenador Fatec Pompeia');
    expect(linhas[1]).toContain('Senha temporária');
    expect(linhas[1]).toContain('Redefinir senha de Coordenação Pompeia');
  });

  it('cria a conta e mostra a senha temporária uma vez, com o foco nela', async () => {
    const { http, fixture, el, preencher } = await montar();
    preencher('input[formControlName=nome]', 'Nova Pessoa');
    preencher('input[type=email]', 'nova@teste.invalid');
    preencher('select[formControlName=unidade]', 'marilia');
    el.querySelector('form')!.dispatchEvent(new Event('submit'));
    const req = http.expectOne((r) => r.method === 'POST' && r.url === '/api/usuarios');
    expect(req.request.body).toEqual({
      nome: 'Nova Pessoa',
      email: 'nova@teste.invalid',
      perfil: 'coordenador',
      unidade: 'marilia',
    });
    req.flush(
      { usuario: { ...COORD, id: 3, nome: 'Nova Pessoa' }, senha_temporaria: 'Abc123-xyz_789Q' },
      { status: 201, statusText: 'Created' },
    );
    TestBed.tick(); // a lista recarrega na próxima detecção de mudanças
    http.expectOne('/api/usuarios').flush([EU, COORD]);
    await fixture.whenStable();
    const aviso = el.querySelector('.sucesso')!;
    expect(aviso.querySelector('code')?.textContent).toBe('Abc123-xyz_789Q');
    expect(document.activeElement).toBe(aviso);
    aviso.querySelectorAll('button')[1].dispatchEvent(new Event('click'));
    await fixture.whenStable();
    expect(el.querySelector('.sucesso')).toBeNull();
  });

  it('coordenador sem unidade não chega à API', async () => {
    const { http, fixture, el, preencher } = await montar();
    preencher('input[formControlName=nome]', 'Sem Unidade');
    preencher('input[type=email]', 'x@teste.invalid');
    el.querySelector('form')!.dispatchEvent(new Event('submit'));
    await fixture.whenStable();
    expect(el.querySelector('[role=alert]')?.textContent).toContain('precisa de uma unidade');
    http.expectNone((r) => r.method === 'POST');
  });

  it('editar manda só nome, perfil e unidade; redefinir pede confirmação', async () => {
    const { http, fixture, el, preencher } = await montar();
    const botoes = [
      ...el.querySelectorAll<HTMLButtonElement>('tbody tr')[1].querySelectorAll('button'),
    ];
    botoes[0].click(); // Editar
    await fixture.whenStable();
    expect(el.querySelector('#form-titulo')?.textContent).toContain('Editar Coordenação Pompeia');
    expect(el.querySelector('input[type=email]')).toBeNull();
    preencher('input[formControlName=nome]', 'Coordenação Nova');
    el.querySelector('form')!.dispatchEvent(new Event('submit'));
    const req = http.expectOne((r) => r.method === 'PATCH' && r.url === '/api/usuarios/2');
    expect(req.request.body).toEqual({
      nome: 'Coordenação Nova',
      perfil: 'coordenador',
      unidade: 'pompeia',
    });
    req.flush({ ...COORD, nome: 'Coordenação Nova' });
    TestBed.tick(); // a lista recarrega na próxima detecção de mudanças
    http.expectOne('/api/usuarios').flush([EU, COORD]);

    vi.spyOn(window, 'confirm').mockReturnValue(false);
    botoes[2].click(); // Redefinir senha, cancelado
    http.expectNone((r) => r.url === '/api/usuarios/2/senha');
  });
});
