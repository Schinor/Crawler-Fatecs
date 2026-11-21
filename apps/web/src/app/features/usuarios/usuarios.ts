import { httpResource } from '@angular/common/http';
import { Component, ElementRef, computed, effect, inject, signal, viewChild } from '@angular/core';
import { FormControl, FormGroup, ReactiveFormsModule, Validators } from '@angular/forms';
import { Observable } from 'rxjs';

import { Api, mensagemDeErro } from '../../api/api';
import { ContaComSenha, Perfil, Unidade, Usuario } from '../../api/tipos';
import { Anuncio } from '../../core/anuncio';
import { Auth } from '../../core/auth';

export const PERFIS: { valor: Perfil; rotulo: string; descricao: string }[] = [
  { valor: 'admin_polo', rotulo: 'Administrador do polo', descricao: 'envia e gerencia tudo' },
  { valor: 'coordenador', rotulo: 'Coordenador', descricao: 'envia documentos da sua unidade' },
  { valor: 'consulta', rotulo: 'Consulta', descricao: 'só consulta' },
];

export function rotuloPerfil(p: Perfil): string {
  return PERFIS.find((x) => x.valor === p)?.rotulo ?? p;
}

/** Contas de acesso (admin do polo): criar, editar, desativar e redefinir a senha. */
@Component({
  selector: 'app-usuarios',
  imports: [ReactiveFormsModule],
  templateUrl: './usuarios.html',
})
export class Usuarios {
  private readonly api = inject(Api);
  private readonly anuncio = inject(Anuncio);
  protected readonly auth = inject(Auth);
  protected readonly perfis = PERFIS;
  protected readonly rotuloPerfil = rotuloPerfil;

  protected readonly contas = httpResource<Usuario[]>(() => this.api.url('/usuarios'), {
    defaultValue: [],
  });
  protected readonly unidades = httpResource<Unidade[]>(() => this.api.url('/unidades'), {
    defaultValue: [],
  });

  /** Formulário de conta nova ou de edição (`editando` = id da conta). */
  protected readonly form = new FormGroup({
    nome: new FormControl('', {
      nonNullable: true,
      validators: [Validators.required, Validators.minLength(2), Validators.maxLength(200)],
    }),
    email: new FormControl('', {
      nonNullable: true,
      validators: [Validators.required, Validators.email, Validators.maxLength(254)],
    }),
    perfil: new FormControl<Perfil>('coordenador', { nonNullable: true }),
    unidade: new FormControl('', { nonNullable: true }),
  });
  protected readonly editando = signal<Usuario | null>(null);
  protected readonly enviando = signal(false);
  protected readonly erro = signal<string | null>(null);
  protected readonly tentou = signal(false);
  /** Senha temporária recém-gerada: aparece uma vez, até fechar o aviso. */
  protected readonly entregue = signal<ContaComSenha | null>(null);
  protected readonly copiada = signal(false);

  protected readonly perfilEscolhido = signal<Perfil>('coordenador');
  protected readonly nomesUnidades = computed(
    () => new Map(this.unidades.value().map((u) => [u.slug, u.nome])),
  );

  private readonly avisoSenha = viewChild<ElementRef<HTMLElement>>('avisoSenha');
  private readonly campoNome = viewChild<ElementRef<HTMLInputElement>>('campoNome');
  private focarFormulario = false;

  constructor() {
    this.form.controls.perfil.valueChanges.subscribe((p) => this.perfilEscolhido.set(p));
    // A senha temporária precisa ser vista: o foco vai para o aviso
    effect(() => this.avisoSenha()?.nativeElement.focus());
    effect(() => {
      const campo = this.campoNome();
      if (campo && this.focarFormulario) {
        this.focarFormulario = false;
        campo.nativeElement.focus();
      }
    });
  }

  protected situacao(u: Usuario): { rotulo: string; classe: string } {
    if (!u.ativo) return { rotulo: 'Desativada', classe: '' };
    if (u.bloqueado) return { rotulo: 'Bloqueada', classe: 'selo-falha' };
    if (u.trocar_senha) return { rotulo: 'Senha temporária', classe: 'selo-atencao' };
    return { rotulo: 'Ativa', classe: 'selo-ok' };
  }

  protected problema(): string | null {
    const c = this.form.controls;
    if (c.nome.invalid) return 'Digite o nome (2 a 200 caracteres).';
    if (!this.editando() && c.email.invalid) return 'Digite um e-mail válido.';
    if (c.perfil.value === 'coordenador' && !c.unidade.value)
      return 'Coordenador precisa de uma unidade.';
    return null;
  }

  protected salvar(): void {
    this.tentou.set(true);
    this.erro.set(null);
    if (this.problema() || this.enviando()) return;
    const { nome, email, perfil, unidade } = this.form.getRawValue();
    const conta = this.editando();
    this.enviando.set(true);
    const pedido: Observable<Usuario | ContaComSenha> = conta
      ? this.api.mudarConta(conta.id, { nome, perfil, unidade: unidade || null })
      : this.api.criarConta({ nome, email, perfil, unidade: unidade || null });
    pedido.subscribe({
      next: (r) => {
        this.enviando.set(false);
        if ('senha_temporaria' in r) {
          this.entregue.set(r);
        } else {
          this.anuncio.dizer(`Conta de ${r.nome} atualizada.`);
        }
        this.limpar();
        this.contas.reload();
      },
      error: (e: unknown) => {
        this.enviando.set(false);
        this.erro.set(mensagemDeErro(e));
      },
    });
  }

  protected editar(u: Usuario): void {
    this.editando.set(u);
    this.entregue.set(null);
    this.form.setValue({
      nome: u.nome,
      email: u.email,
      perfil: u.perfil,
      unidade: u.unidade_slug ?? '',
    });
    this.focarFormulario = true;
    // O formulário já existe; o efeito só roda se o elemento mudar
    queueMicrotask(() => this.campoNome()?.nativeElement.focus());
  }

  protected limpar(): void {
    this.editando.set(null);
    this.tentou.set(false);
    this.form.reset({ nome: '', email: '', perfil: 'coordenador', unidade: '' });
  }

  protected alternarAtiva(u: Usuario): void {
    const acao = u.ativo ? 'Desativar' : 'Reativar';
    if (u.ativo && !confirm(`${acao} a conta de ${u.nome}? Ela perde o acesso na hora.`)) return;
    this.erro.set(null);
    this.api.mudarConta(u.id, { ativo: !u.ativo }).subscribe({
      next: (r) => {
        this.anuncio.dizer(`Conta de ${r.nome} ${r.ativo ? 'reativada' : 'desativada'}.`);
        this.contas.reload();
      },
      error: (e: unknown) => this.erro.set(mensagemDeErro(e)),
    });
  }

  protected redefinir(u: Usuario): void {
    if (!confirm(`Gerar uma senha temporária para ${u.nome}? A senha atual deixa de valer.`))
      return;
    this.erro.set(null);
    this.api.redefinirSenha(u.id).subscribe({
      next: (r) => {
        this.entregue.set(r);
        this.contas.reload();
      },
      error: (e: unknown) => this.erro.set(mensagemDeErro(e)),
    });
  }

  protected async copiar(senha: string): Promise<void> {
    try {
      await navigator.clipboard.writeText(senha);
      this.copiada.set(true);
      this.anuncio.dizer('Senha copiada.');
    } catch {
      this.anuncio.dizer('Não foi possível copiar. Selecione a senha e copie à mão.');
    }
  }

  protected fecharAviso(): void {
    this.entregue.set(null);
    this.copiada.set(false);
  }
}
