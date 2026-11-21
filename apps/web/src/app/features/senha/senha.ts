import { Component, inject, signal } from '@angular/core';
import { FormControl, FormGroup, ReactiveFormsModule, Validators } from '@angular/forms';
import { ActivatedRoute, Router } from '@angular/router';

import { Api, mensagemDeErro } from '../../api/api';
import { Anuncio } from '../../core/anuncio';
import { Auth } from '../../core/auth';

export const SENHA_MINIMA = 12;

/** Trocar a própria senha. Obrigatório no primeiro acesso com senha temporária. */
@Component({
  selector: 'app-senha',
  imports: [ReactiveFormsModule],
  templateUrl: './senha.html',
})
export class Senha {
  private readonly api = inject(Api);
  private readonly router = inject(Router);
  private readonly rota = inject(ActivatedRoute);
  private readonly anuncio = inject(Anuncio);
  protected readonly auth = inject(Auth);
  protected readonly minima = SENHA_MINIMA;

  protected readonly form = new FormGroup({
    atual: new FormControl('', { nonNullable: true, validators: [Validators.required] }),
    nova: new FormControl('', {
      nonNullable: true,
      validators: [
        Validators.required,
        Validators.minLength(SENHA_MINIMA),
        Validators.maxLength(128),
      ],
    }),
    confirmacao: new FormControl('', { nonNullable: true, validators: [Validators.required] }),
  });
  protected readonly enviando = signal(false);
  protected readonly erro = signal<string | null>(null);
  protected readonly tentou = signal(false);

  private destino(): string {
    const voltar = this.rota.snapshot.queryParamMap.get('voltar') ?? '/';
    return voltar.startsWith('/') && !voltar.startsWith('//') ? voltar : '/';
  }

  protected problema(): string | null {
    const { nova, confirmacao } = this.form.getRawValue();
    if (this.form.controls.atual.invalid) return 'Digite a senha atual.';
    if (this.form.controls.nova.invalid)
      return `A senha nova precisa ter de ${SENHA_MINIMA} a 128 caracteres.`;
    if (nova !== confirmacao) return 'A confirmação não é igual à senha nova.';
    return null;
  }

  protected trocar(): void {
    this.tentou.set(true);
    this.erro.set(null);
    if (this.problema() || this.enviando()) return;
    const { atual, nova } = this.form.getRawValue();
    this.enviando.set(true);
    this.api.trocarSenha(atual, nova).subscribe({
      next: () => {
        // O token novo traz a conta sem a marca de senha temporária
        this.auth.renovar().subscribe(() => {
          this.enviando.set(false);
          this.anuncio.dizer('Senha trocada.');
          void this.router.navigateByUrl(this.destino());
        });
      },
      error: (e: unknown) => {
        this.enviando.set(false);
        this.tentou.set(false); // só o erro da API, sem o aviso de campo vazio
        this.form.controls.atual.reset();
        this.erro.set(mensagemDeErro(e));
      },
    });
  }
}
