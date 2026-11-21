"""Linha de comando do crawler: `uv run fatecorg-crawler --help`."""

import json
import socket
import time
from collections import Counter
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Annotated

import typer

from fatecorg_core.db import sessao
from fatecorg_core.domain import Aviso, Coleta, OrigemExecucao, StatusColeta, Unidade
from fatecorg_core.notificacoes import NotificacaoSettings, despachar_pendentes, enviar_email
from fatecorg_core.repositories import CatalogoRepo, ExecucaoRepo
from fatecorg_crawler.agendamento import (
    CODIGO_NADA_LIDO,
    fim_do_log,
    montar_email_falha,
    nada_lido,
    redigir,
    segredos_conhecidos,
)
from fatecorg_crawler.avisos import Atualizacao, montar_email
from fatecorg_crawler.config import CrawlerSettings
from fatecorg_crawler.discover import encontrar_links_ppc
from fatecorg_crawler.fetch import Fetcher
from fatecorg_crawler.pipeline import Coletor, carregar_unidades
from fatecorg_crawler.sink import JsonlSink, RepoSink, Sink
from fatecorg_crawler.sources import adaptador_para

app = typer.Typer(help="Crawler do FatecOrg: coleta os documentos curriculares das Fatecs.")

OpcaoSink = Annotated[
    str | None, typer.Option("--sink", help="jsonl (data/) ou banco (Postgres + Garage)")
]


def _abrir_sink(settings: CrawlerSettings, escolha: str | None) -> Sink:
    escolha = escolha or settings.sink
    if escolha == "jsonl":
        return JsonlSink(settings.data_dir)
    if escolha == "banco":
        from fatecorg_core.db import criar_engine
        from fatecorg_core.storage import S3Storage

        return RepoSink(criar_engine(), S3Storage())
    raise typer.BadParameter(f"sink '{escolha}' desconhecido (use jsonl ou banco)")


def _escolher(unidade: str | None, todas: bool, saida: Sink | None = None) -> list[Unidade]:
    """Com o banco, o catálogo vem dele (cadastro pela tela); sem banco, do seed YAML."""
    unidades = saida.unidades() if isinstance(saida, RepoSink) else carregar_unidades()
    if isinstance(saida, RepoSink) and not unidades:
        raise typer.BadParameter("o catálogo do banco está vazio: rode fatecorg-crawler semear")
    if todas:
        return [u for u in unidades if u.ativa]
    escolhidas = [u for u in unidades if u.slug == unidade]
    if not escolhidas:
        slugs = ", ".join(u.slug for u in unidades)
        raise typer.BadParameter(f"unidade '{unidade}' não está no seed ({slugs})")
    return escolhidas


@app.command()
def unidades(sink: OpcaoSink = None) -> None:
    """Lista as unidades: do banco com `--sink banco`, senão do seed YAML."""
    settings = CrawlerSettings()
    saida = _abrir_sink(settings, sink)
    lista = saida.unidades() if isinstance(saida, RepoSink) else carregar_unidades()
    for u in lista:
        typer.echo(f"{u.slug:<20} {u.plataforma:<14} {u.site_url}  ({len(u.cursos)} cursos)")


@app.command()
def inventario(unidade: Annotated[str, typer.Option(help="slug da unidade")]) -> None:
    """Visita as páginas de curso e mostra os documentos candidatos, sem baixar nada."""
    settings = CrawlerSettings()
    (u,) = _escolher(unidade, False)
    with Fetcher(settings) as fetcher:
        for pagina in adaptador_para(u.plataforma).paginas_de_curso(u, fetcher):
            resp = fetcher.get(pagina.url, unidade=u.slug)
            typer.secho(f"\n{pagina.curso_nome}  [{resp.status}] {pagina.url}", bold=True)
            candidatos = encontrar_links_ppc(resp.texto(), resp.url)
            if not candidatos:
                typer.echo("  (nenhum documento curricular encontrado)")
            for c in candidatos:
                typer.echo(f"  {c.tipo:<10} {c.pontos:>3}  {c.origem:<6} {c.texto[:70]}")
                typer.echo(f"  {'':<10} {'':>3}  {'':<6} {c.url}")


def _coletar(settings: CrawlerSettings, saida: Sink, unidades: list[Unidade]) -> list[Coleta]:
    """Uma rodada: coleta as unidades, atualiza os avisos e avisa das versões novas."""
    inicio = time.monotonic()
    coletas: list[Coleta] = []
    with Fetcher(settings) as fetcher:
        coletor = Coletor(settings, fetcher, saida)
        for u in unidades:
            typer.secho(f"== {u.nome}", bold=True)
            for c in coletor.coletar_unidade(u):
                coletas.append(c)
                extra = c.detalhe.get("tipo_documento") or ""
                erro = c.detalhe.get("erro") or ""
                typer.echo(f"  {c.status:<12} {c.curso_nome[:45]:<45} {extra:<10} {erro}")
    resumo = Counter(c.status.value for c in coletas)
    typer.echo(f"\n{dict(resumo)} em {time.monotonic() - inicio:.0f}s")
    for slug, cursos in coletor.cursos_nao_cadastrados.items():
        for url, nome in saida.registrar_sugestoes(slug, cursos).items():
            typer.secho(
                f"Curso no site e não cadastrado: {slug} · {nome} ({url}). "
                "Cadastre em Cadastro (site) para coletá-lo.",
                fg=typer.colors.YELLOW,
            )
    _notificar(saida.atualizar_avisos(coletas))
    _avisar_versoes_novas(saida)
    return coletas


def _agora() -> datetime:
    return datetime.now(UTC)


@app.command()
def run(
    unidade: Annotated[str | None, typer.Option(help="slug da unidade, ex.: pompeia")] = None,
    todas: Annotated[bool, typer.Option("--todas", help="todas as unidades ativas")] = False,
    sink: OpcaoSink = None,
    origem: Annotated[
        OrigemExecucao, typer.Option(help="como a rodada começou (vai para o registro)")
    ] = OrigemExecucao.TERMINAL,
) -> None:
    """Coleta completa: páginas → documentos → download → versões novas no sink.

    Com `--sink banco`, a rodada entra no registro de execuções (Unidades e coletas).
    Sai com código 2 se nenhuma página foi lida (sem rede ou sites fora do ar).
    """
    if not unidade and not todas:
        raise typer.BadParameter("use --unidade <slug> ou --todas")
    settings = CrawlerSettings()
    saida = _abrir_sink(settings, sink)
    escolhidas = _escolher(unidade, todas, saida)
    if not isinstance(saida, RepoSink):
        coletas = _coletar(settings, saida, escolhidas)
    else:
        with sessao(saida.engine) as s:
            execucao_id = ExecucaoRepo(s).iniciar(origem, None if todas else unidade, _agora())
        coletas: list[Coleta] = []
        erro = None
        try:
            coletas = _coletar(settings, saida, escolhidas)
        except Exception as e:
            erro = e.__class__.__name__
            raise
        finally:
            with sessao(saida.engine) as s:
                ExecucaoRepo(s).terminar(execucao_id, _agora(), coletas, erro)
    if nada_lido(coletas):
        typer.secho("Nenhuma página foi lida: confira a rede.", fg=typer.colors.RED)
        raise typer.Exit(CODIGO_NADA_LIDO)


@app.command()
def atender(
    intervalo: Annotated[float, typer.Option(help="segundos entre as consultas à fila")] = 10.0,
    uma_vez: Annotated[
        bool, typer.Option("--uma-vez", help="atende o que houver na fila e sai")
    ] = False,
) -> None:
    """Atende os pedidos de "Coletar agora" feitos pelo site (admin do polo).

    Rode como serviço na máquina do crawler (ao lado do agendamento semanal). Uma rodada de cada
    vez; uma rodada que ficou em andamento por mais de duas horas é dada como interrompida.
    """
    settings = CrawlerSettings()
    saida = _abrir_sink(settings, "banco")
    if not isinstance(saida, RepoSink):
        raise typer.BadParameter("atender só funciona com o banco (DATABASE_URL)")
    with sessao(saida.engine) as s:
        interrompidas = ExecucaoRepo(s).interromper_antigas(_agora())
    if interrompidas:
        typer.secho(
            f"{interrompidas} rodada(s) interrompida(s) liberada(s).", fg=typer.colors.YELLOW
        )
    typer.echo("Esperando pedidos de coleta… (Ctrl+C para sair)")
    try:
        while True:
            with sessao(saida.engine) as s:
                pedido = ExecucaoRepo(s).pegar_proxima(_agora())
            if pedido is None:
                if uma_vez:
                    return
                time.sleep(intervalo)
                continue
            alvo = pedido.unidade_slug or "todas as unidades"
            typer.secho(f"\nPedido {pedido.id} ({pedido.pedida_por or 'site'}): {alvo}", bold=True)
            coletas: list[Coleta] = []
            erro = None
            try:
                unidades = _escolher(pedido.unidade_slug, pedido.unidade_slug is None, saida)
                coletas = _coletar(settings, saida, unidades)
            except (typer.BadParameter, OSError, RuntimeError, ValueError) as e:
                # Um pedido que falha não derruba o worker: fica registrado e a fila segue
                erro = e.__class__.__name__
                typer.secho(f"Falha no pedido {pedido.id}: {erro}", fg=typer.colors.RED)
            with sessao(saida.engine) as s:
                ExecucaoRepo(s).terminar(pedido.id, _agora(), coletas, erro)
    except KeyboardInterrupt:
        typer.echo("Encerrado.")


def _enviar(assunto: str, corpo: str) -> None:
    notificacao = NotificacaoSettings()
    if not notificacao.email_configurado:
        typer.echo("(e-mail não enviado: configure NOTIFICACAO_SMTP_HOST no .env)")
        return
    try:
        enviar_email(notificacao, assunto, corpo)
    except OSError as e:  # smtplib.SMTPException herda de OSError
        typer.secho(f"Falha ao enviar o e-mail: {e.__class__.__name__}", fg=typer.colors.RED)
    else:
        typer.echo(f"E-mail enviado para {len(notificacao.lista_destinatarios)} destinatário(s).")


def _avisar_versoes_novas(saida: Sink) -> None:
    """Só no banco: no modo JSONL da Fase 1 não existe a fila de avisos."""
    if not isinstance(saida, RepoSink):
        return
    resultado = despachar_pendentes(saida.engine, NotificacaoSettings())
    if resultado.erro:
        typer.secho(f"Aviso de versões não enviado: {resultado.erro}", fg=typer.colors.RED)
    elif resultado.enviadas:
        typer.echo(f"E-mail de {resultado.enviadas} versão(ões) nova(s) enviado.")


def _notificar(atualizacao: Atualizacao) -> None:
    """Mostra os avisos novos e, se o SMTP estiver no .env, manda e-mail ao responsável."""
    for a in atualizacao.resolvidos:
        typer.secho(f"  resolvido: {a.unidade_slug} / {a.curso_nome}", fg=typer.colors.GREEN)
    if not atualizacao.novos:
        if atualizacao.abertos:
            typer.echo(f"{len(atualizacao.abertos)} aviso(s) aberto(s): fatecorg-crawler avisos")
        return
    assunto, corpo = montar_email(atualizacao.novos, datetime.now(UTC))
    typer.secho(f"\n{assunto}\n{corpo}", fg=typer.colors.YELLOW)
    _enviar(assunto, corpo)


@app.command("notificar-falha")
def notificar_falha(
    log: Annotated[Path, typer.Option(help="log da rodada que falhou")],
    codigo: Annotated[int, typer.Option(help="código de saída do run")],
) -> None:
    """Avisa o responsável que a coleta agendada falhou (usado por scripts/coleta-semanal.sh)."""
    trecho = redigir(fim_do_log(log), segredos_conhecidos())
    assunto, corpo = montar_email_falha(
        codigo, log.resolve(), trecho, datetime.now(), socket.gethostname()
    )
    typer.secho(assunto, fg=typer.colors.RED)
    _enviar(assunto, corpo)


@app.command()
def avisos(sink: OpcaoSink = None) -> None:
    """Lista os avisos abertos (documentos que o crawler não pôde baixar), por unidade."""
    settings = CrawlerSettings()
    abertos = _abrir_sink(settings, sink).avisos_abertos()
    if not abertos:
        typer.echo("Nenhum aviso aberto.")
        return
    por_unidade: dict[str, list[Aviso]] = {}
    for a in abertos:
        por_unidade.setdefault(a.unidade_slug, []).append(a)
    for unidade, lista in sorted(por_unidade.items()):
        typer.secho(f"== {unidade}", bold=True)
        for a in lista:
            typer.echo(f"  {a.tipo:<16} {a.curso_nome[:45]:<45} desde {a.detectado_em:%d/%m/%Y}")
            typer.echo(f"  {'':<16} {a.arquivo_url}")
    if len(por_unidade) > 1:
        typer.secho(
            "\nMais de uma unidade com o mesmo problema: mapear uma solução (docs/decisoes.md).",
            fg=typer.colors.YELLOW,
        )


@app.command()
def importar() -> None:
    """Copia a saída da Fase 1 (data/) para o banco e o Garage. Pode rodar mais de uma vez."""
    from fatecorg_crawler.importar import importar as importar_dados

    settings = CrawlerSettings()
    destino = _abrir_sink(settings, "banco")
    if not isinstance(destino, RepoSink):
        raise typer.BadParameter("importar só grava no banco (--sink banco)")
    _semear(destino, sobrescrever=False)  # as versões precisam das unidades no banco
    total = importar_dados(JsonlSink(settings.data_dir), destino)
    for nome, n in sorted(total.items()):
        typer.echo(f"{nome:<22} {n}")


def _semear(destino: RepoSink, *, sobrescrever: bool) -> None:
    with sessao(destino.engine) as s:
        CatalogoRepo(s).sincronizar(carregar_unidades(), sobrescrever=sobrescrever)


@app.command()
def semear(
    sobrescrever: Annotated[
        bool, typer.Option("--sobrescrever", help="volta nomes e páginas ao que está no YAML")
    ] = False,
) -> None:
    """Carga inicial do catálogo: copia do seed YAML para o banco as unidades e os cursos que
    faltam. O que já existe (e foi editado na tela) fica como está, salvo com --sobrescrever."""
    destino = _abrir_sink(CrawlerSettings(), "banco")
    if not isinstance(destino, RepoSink):
        raise typer.BadParameter("semear só grava no banco")
    _semear(destino, sobrescrever=sobrescrever)
    with sessao(destino.engine) as s:
        lista = CatalogoRepo(s).listar(somente_ativos=False)
    typer.echo(f"{len(lista)} unidade(s), {sum(len(u.cursos) for u in lista)} curso(s) no banco.")


@app.command()
def indexar() -> None:
    """Copia para o banco o texto das versões já gravadas, para a busca (migration 0002)."""
    from fatecorg_core.db import criar_engine
    from fatecorg_core.storage import S3Storage
    from fatecorg_crawler.importar import indexar_textos

    total = indexar_textos(criar_engine(), S3Storage())
    typer.echo(f"{total} versão(ões) indexada(s).")


@app.command()
def reprocessar(
    data: Annotated[str, typer.Option(help="dia da coleta, AAAA-MM-DD")] = str(date.today()),
) -> None:
    """Roda o parser sobre o HTML salvo em data/raw/<unidade>/<data>/, sem acessar a rede."""
    settings = CrawlerSettings()
    metas = sorted((settings.data_dir / "raw").glob(f"*/{data}/*.meta.json"))
    if not metas:
        typer.echo(f"Nenhum HTML salvo em {data}.")
        raise typer.Exit(1)
    for meta_path in metas:
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        html_path = meta_path.with_name(meta_path.name.removesuffix(".meta.json") + ".html")
        html = html_path.read_text(encoding="utf-8", errors="replace")
        candidatos = encontrar_links_ppc(html, meta["url_final"])
        typer.secho(f"\n{meta['url']}  ({meta_path.parts[-3]})", bold=True)
        for c in candidatos:
            typer.echo(f"  {c.tipo:<10} {c.pontos:>3}  {c.texto[:70]}")
        if not candidatos:
            typer.echo("  (nenhum documento curricular)")


@app.command()
def relatorio() -> None:
    """Resume data/coletas.jsonl: situação de cada curso na última rodada e versões guardadas."""
    settings = CrawlerSettings()
    sink = JsonlSink(settings.data_dir)
    coletas = sink.ler_coletas()
    if not coletas:
        typer.echo("Nenhuma coleta registrada ainda. Rode: fatecorg-crawler run --todas")
        raise typer.Exit(1)

    ultima: dict[tuple[str, str], list[Coleta]] = {}
    for c in coletas:
        chave = (c.unidade_slug, c.curso_slug)
        if chave not in ultima or c.iniciada_em > ultima[chave][0].iniciada_em:
            ultima[chave] = [c]
        elif c.iniciada_em == ultima[chave][0].iniciada_em:
            ultima[chave].append(c)

    versoes = Counter((p.unidade_slug, p.curso_slug) for p in sink.ler_ppcs())
    com_documento = {StatusColeta.NOVO_PPC, StatusColeta.SEM_MUDANCA}
    cobertos = 0
    for (u_slug, c_slug), lista in sorted(ultima.items()):
        achou = any(c.status in com_documento for c in lista)
        cobertos += achou
        status = ", ".join(sorted({c.status.value for c in lista}))
        cor = typer.colors.GREEN if achou else typer.colors.RED
        nome = lista[0].curso_nome[:50]
        typer.secho(
            f"{u_slug:<10} {nome:<50} {status:<28} {versoes[(u_slug, c_slug)]} versões", fg=cor
        )
    typer.echo(f"\nCobertura: {cobertos}/{len(ultima)} cursos com documento encontrado")


if __name__ == "__main__":
    app()
