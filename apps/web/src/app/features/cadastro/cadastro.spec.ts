import { TestBed } from '@angular/core/testing';
import { vi } from 'vitest';

import { SugestaoCurso, Unidade } from '../../api/tipos';
import { Anuncio } from '../../core/anuncio';
import { configurar, responder } from '../../testes/configurar';
import { UNIDADES } from '../../testes/dados';
import { Cadastro } from './cadastro';

const COM_INATIVO: Unidade[] = UNIDADES.map((u) =>
  u.slug === 'pompeia'
    ? { ...u, cursos: u.cursos.map((c, i) => (i === 1 ? { ...c, ativo: false } : c)) }
    : u,
);
const SUGESTAO: SugestaoCurso = {
  id: 7,
  unidade_slug: 'marilia',
  nome: 'Desenvolvimento de Software Multiplataforma',
  url: 'https://fatecmarilia.cps.sp.gov.br/dsm/',
  visto_em: '2026-11-22T03:00:00Z',
};

describe('Cadastro', () => {
  async function montar(sugestoes: SugestaoCurso[] = [SUGESTAO]) {
    const http = configurar();
    const fixture = TestBed.createComponent(Cadastro);
    document.body.append(fixture.nativeElement);
    fixture.detectChanges();
    responder(http, '/cadastro', COM_INATIVO);
    responder(http, '/cadastro/sugestoes', sugestoes);
    await fixture.whenStable();
    const el = fixture.nativeElement as HTMLElement;
    const recarregar = () => {
      TestBed.tick();
      http.expectOne('/api/cadastro').flush(COM_INATIVO);
      http.expectOne('/api/cadastro/sugestoes').flush([]);
    };
    return { http, fixture, el, recarregar };
  }

  it('mostra as unidades com os cursos, inclusive os fora da coleta', async () => {
    const { el } = await montar([]);
    const pompeia = el.querySelector('#cad-pompeia')!.closest('section')!;
    const situacoes = [...pompeia.querySelectorAll('tbody .selo')].map((s) =>
      s.textContent?.trim(),
    );
    expect(situacoes).toEqual(['Coletado', 'Fora da coleta']);
    expect(el.textContent).not.toContain('Encontrados no site');
  });

  it('cadastrar uma sugestão abre o formulário preenchido e cria o curso', async () => {
    const { http, fixture, el, recarregar } = await montar();
    const sugestoes = el.querySelector('[aria-labelledby=sugestoes-titulo]')!;
    expect(sugestoes.textContent).toContain('Desenvolvimento de Software Multiplataforma');
    sugestoes.querySelector('button')!.click();
    await fixture.whenStable();
    expect(el.querySelector('#form-cadastro-titulo')?.textContent).toContain(
      'Novo curso em Fatec Marília',
    );
    expect(el.querySelector<HTMLInputElement>('input[formControlName=url]')!.value).toBe(
      SUGESTAO.url,
    );
    el.querySelector('form')!.dispatchEvent(new Event('submit'));
    const req = http.expectOne(
      (r) => r.method === 'POST' && r.url === '/api/cadastro/unidades/marilia/cursos',
    );
    expect(req.request.body).toEqual({ nome: SUGESTAO.nome, url: SUGESTAO.url });
    req.flush({ slug: 'dsm', nome: SUGESTAO.nome, url: SUGESTAO.url, ativo: true });
    recarregar();
    await new Promise((r) => setTimeout(r, 150));
    expect(TestBed.inject(Anuncio).mensagem()).toContain('entra na próxima coleta');
  });

  it('ignorar uma sugestão chama a API', async () => {
    const { http, el, recarregar } = await montar();
    const botoes = el.querySelectorAll<HTMLButtonElement>(
      '[aria-labelledby=sugestoes-titulo] button',
    );
    botoes[1].click();
    http
      .expectOne((r) => r.method === 'POST' && r.url === '/api/cadastro/sugestoes/7/ignorar')
      .flush(null);
    recarregar();
  });

  it('unidade nova confere o identificador antes de chamar a API', async () => {
    const { http, fixture, el } = await montar([]);
    const preencher = (nome: string, valor: string) => {
      const campo = el.querySelector<HTMLInputElement>(`input[formControlName=${nome}]`)!;
      campo.value = valor;
      campo.dispatchEvent(new Event('input'));
    };
    preencher('slug', 'Garça!');
    preencher('nome', 'Fatec Garça');
    preencher('cidade', 'Garça');
    preencher('url', 'https://fatecgarca.edu.br');
    el.querySelector('form')!.dispatchEvent(new Event('submit'));
    await fixture.whenStable();
    expect(el.querySelector('[role=alert]')?.textContent).toContain('identificador');
    http.expectNone((r) => r.method === 'POST');
    preencher('slug', 'garca');
    el.querySelector('form')!.dispatchEvent(new Event('submit'));
    const req = http.expectOne((r) => r.method === 'POST' && r.url === '/api/cadastro/unidades');
    expect(req.request.body).toEqual({
      slug: 'garca',
      nome: 'Fatec Garça',
      cidade: 'Garça',
      site_url: 'https://fatecgarca.edu.br',
      plataforma: 'wordpress',
    });
  });

  it('desativar unidade pede confirmação', async () => {
    const { http, el } = await montar([]);
    vi.spyOn(window, 'confirm').mockReturnValue(false);
    const pompeia = el.querySelector('#cad-pompeia')!.closest('section')!;
    [...pompeia.querySelectorAll<HTMLButtonElement>('.cartao-cabeca button')][1].click();
    http.expectNone((r) => r.method === 'PATCH');
  });
});
