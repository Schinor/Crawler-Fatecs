/** Caminho sem query string nem fragmento: filtros e buscas na URL não são "outra página". */
export function caminho(url: string): string {
  return url.split(/[?#]/)[0];
}

/**
 * Leva o foco ao título da página nova. Sem isso, depois de um clique no menu o foco fica no link
 * e o leitor de tela não percebe que a página mudou.
 */
export function focarTitulo(raiz: ParentNode = document): void {
  const alvo =
    raiz.querySelector<HTMLElement>('main h1') ?? raiz.querySelector<HTMLElement>('main');
  if (!alvo) return;
  if (!alvo.hasAttribute('tabindex')) alvo.setAttribute('tabindex', '-1');
  alvo.focus();
}
