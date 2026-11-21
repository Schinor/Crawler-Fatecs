import { Signal, computed, inject } from '@angular/core';
import { CanActivateFn, Router } from '@angular/router';

import { Auth } from './auth';

/**
 * Espera a sessão ser restaurada e confere a permissão. A API confere de novo; isto é só a tela.
 * Com senha temporária, qualquer área restrita leva antes à troca de senha.
 */
function exigir(
  permissao: (auth: Auth) => Signal<boolean>,
  aceitaSenhaTemporaria = false,
): CanActivateFn {
  return async (_rota, estado) => {
    const auth = inject(Auth);
    const router = inject(Router);
    await auth.restaurar();
    if (!permissao(auth)()) {
      return router.createUrlTree(['/entrar'], { queryParams: { voltar: estado.url } });
    }
    if (auth.usuario()?.trocar_senha && !aceitaSenhaTemporaria) {
      return router.createUrlTree(['/conta/senha'], { queryParams: { voltar: estado.url } });
    }
    return true;
  };
}

export const exigirEnvio = exigir((auth) => auth.podeEnviar);
export const exigirAdmin = exigir((auth) => auth.ehAdmin);
/** Trocar a senha: basta estar logado, inclusive (e principalmente) com senha temporária. */
export const exigirLogin = exigir((auth) => computed(() => !!auth.usuario()), true);
