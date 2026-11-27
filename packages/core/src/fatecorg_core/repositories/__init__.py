"""Repositórios: leem e gravam o domínio no banco. Quem chama controla a transação (`sessao`).

Entram e saem entidades de `domain` (`PPCEncontrado`, `Coleta`, `Aviso`), não linhas do banco,
para que crawler e API não dependam do formato das tabelas.
"""

import re
import unicodedata
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Literal
from urllib.parse import urlsplit

from sqlalchemy import Select, and_, delete, func, literal, select, update
from sqlalchemy.orm import Session, joinedload, selectinload, undefer

from fatecorg_core.busca import OPCOES_HEADLINE, Trecho, buscar_simples, trechos_do_headline
from fatecorg_core.db import (
    AvisoDB,
    ColetaDB,
    CursoDB,
    CursoSugeridoDB,
    NotificacaoDB,
    PPCVersaoDB,
    UnidadeDB,
    vetor_busca,
)
from fatecorg_core.db.tabelas import CONFIG_BUSCA
from fatecorg_core.domain import (
    Aviso,
    Coleta,
    CursoSeed,
    PPCEncontrado,
    SugestaoCurso,
    TipoDocumento,
    Unidade,
)
from fatecorg_core.repositories.execucoes import ColetaJaPedida, ExecucaoRepo, resumo_da_rodada
from fatecorg_core.repositories.usuarios import (
    EmailJaCadastrado,
    SessaoLoginRepo,
    UltimoAdmin,
    UnidadeObrigatoria,
    UsuarioRepo,
)

SEM_CURSO = "-"  # curso_slug das coletas que falharam na home da unidade


class UnidadeDesconhecida(LookupError):
    pass


class UnidadeJaExiste(ValueError):
    pass


class CursoJaExiste(ValueError):
    pass


class PaginaForaDoSite(ValueError):
    """A página do curso precisa estar no mesmo domínio do site da unidade."""


def slug_de(nome: str) -> str:
    """'CST em Gestão Comercial' → 'cst-em-gestao-comercial' (máximo de 100 caracteres)."""
    sem_acento = unicodedata.normalize("NFKD", nome).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", sem_acento.lower()).strip("-")[:100] or "curso"


def _host(url: str) -> str:
    return (urlsplit(url).hostname or "").lower()


def _endereco(url: str) -> tuple[str, int | None]:
    """Host e porta. As portas padrão (80 e 443) contam como a mesma: o site pode estar em http e
    a página em https. Outra porta é outro serviço na máquina (achado B-4 da rodada 2)."""
    partes = urlsplit(url)
    porta = partes.port
    return (partes.hostname or "").lower(), None if porta in (None, 80, 443) else porta


def _para_unidade(u: UnidadeDB, somente_ativos: bool) -> Unidade:
    cursos = [c for c in u.cursos if c.ativo or not somente_ativos]
    return Unidade.model_validate(
        {
            "slug": u.slug,
            "nome": u.nome,
            "cidade": u.cidade,
            "site_url": u.site_url,
            "plataforma": u.plataforma,
            "ativa": u.ativa,
            "cursos": [
                {"slug": c.slug, "nome": c.nome, "url": c.pagina_url or u.site_url,
                 "ativo": c.ativo}
                for c in sorted(cursos, key=lambda c: c.slug)
            ],
        }
    )  # fmt: skip


class CatalogoRepo:
    """Unidades e cursos. Desde 22/11/2026 o banco é a fonte (cadastro pela tela); o seed YAML
    só faz a carga inicial (`sincronizar`, pelo `fatecorg-crawler semear`)."""

    def __init__(self, s: Session):
        self.s = s

    def sincronizar(self, unidades: list[Unidade], *, sobrescrever: bool = True) -> None:
        """Carrega unidades e cursos (do seed). Nunca apaga: o histórico depende deles.

        Com `sobrescrever=False`, só cria o que falta: o que foi editado na tela fica como está.
        """
        for u in unidades:
            db = self.unidade(u.slug)
            nova = db is None
            if db is None:
                db = UnidadeDB(slug=u.slug)
            if nova or sobrescrever:
                db.nome, db.cidade, db.site_url = u.nome, u.cidade, str(u.site_url)
                db.plataforma, db.ativa = u.plataforma, u.ativa
            self.s.add(db)
            self.s.flush()
            for c in u.cursos:
                self.curso(u.slug, c.slug, c.nome, str(c.url), atualizar=sobrescrever)

    def listar(self, *, somente_ativos: bool = True) -> list[Unidade]:
        """Unidades e cursos. Por padrão, só os ativos (o que o crawler visita e o site mostra)."""
        q = select(UnidadeDB).options(selectinload(UnidadeDB.cursos)).order_by(UnidadeDB.slug)
        if somente_ativos:
            q = q.where(UnidadeDB.ativa.is_(True))
        return [_para_unidade(u, somente_ativos) for u in self.s.scalars(q)]

    def curso_existente(self, unidade_slug: str, curso_slug: str) -> CursoDB | None:
        return self.s.scalar(
            select(CursoDB)
            .join(CursoDB.unidade)
            .where(UnidadeDB.slug == unidade_slug, CursoDB.slug == curso_slug)
        )

    def unidade(self, slug: str) -> UnidadeDB | None:
        return self.s.scalar(select(UnidadeDB).where(UnidadeDB.slug == slug))

    def curso(
        self,
        unidade_slug: str,
        curso_slug: str,
        nome: str | None = None,
        pagina_url: str | None = None,
        *,
        atualizar: bool = False,
    ) -> CursoDB:
        """Busca o curso; cria se não existir (o adaptador pode descobrir cursos não cadastrados).

        Um curso que já existe só muda com `atualizar=True`: o crawler nunca desfaz o que foi
        editado na tela.
        """
        unidade = self.unidade(unidade_slug)
        if unidade is None:
            raise UnidadeDesconhecida(f"unidade '{unidade_slug}' não está no banco")
        curso = self.s.scalar(
            select(CursoDB).where(CursoDB.unidade_id == unidade.id, CursoDB.slug == curso_slug)
        )
        if curso is None:
            curso = CursoDB(
                unidade=unidade, slug=curso_slug, nome=nome or curso_slug, pagina_url=pagina_url,
                ativo=True,
            )  # fmt: skip
            self.s.add(curso)
        elif atualizar:
            if nome:
                curso.nome = nome
            if pagina_url:
                curso.pagina_url = pagina_url
        self.s.flush()
        return curso

    # --- Cadastro pela tela (admin do polo) ---

    def criar_unidade(self, u: Unidade) -> Unidade:
        if self.unidade(u.slug) is not None:
            raise UnidadeJaExiste(u.slug)
        db = UnidadeDB(
            slug=u.slug, nome=u.nome, cidade=u.cidade, site_url=str(u.site_url),
            plataforma=u.plataforma, ativa=True,
        )  # fmt: skip
        self.s.add(db)
        self.s.flush()
        self.s.refresh(db, ["cursos"])
        return _para_unidade(db, somente_ativos=False)

    def atualizar_unidade(self, slug: str, **campos: Any) -> Unidade | None:
        """Campos: nome, cidade, site_url, plataforma, ativa (só os que vierem)."""
        db = self.unidade(slug)
        if db is None:
            return None
        for chave, valor in campos.items():
            if valor is not None:
                setattr(db, chave, str(valor) if chave == "site_url" else valor)
        self.s.flush()
        return _para_unidade(db, somente_ativos=False)

    def _conferir_pagina(self, unidade: UnidadeDB, url: str, ignorar_id: int | None = None):
        if _endereco(url) != _endereco(unidade.site_url):
            raise PaginaForaDoSite(f"a página precisa estar em {_host(unidade.site_url)}")
        normal = url.rstrip("/")
        for c in unidade.cursos:
            if c.id != ignorar_id and (c.pagina_url or "").rstrip("/") == normal:
                raise CursoJaExiste(c.nome)

    def criar_curso(self, unidade_slug: str, nome: str, url: str) -> CursoSeed:
        """Curso novo; o slug sai do nome. Tira o curso da lista de sugestões, se estava lá."""
        unidade = self.unidade(unidade_slug)
        if unidade is None:
            raise UnidadeDesconhecida(unidade_slug)
        self._conferir_pagina(unidade, url)
        existentes = {c.slug for c in unidade.cursos}
        base = slug_de(nome)
        slug, n = base, 2
        while slug in existentes:
            slug, n = f"{base[:96]}-{n}", n + 1
        db = CursoDB(unidade=unidade, slug=slug, nome=nome, pagina_url=url, ativo=True)
        self.s.add(db)
        self.s.execute(
            delete(CursoSugeridoDB).where(
                CursoSugeridoDB.unidade_id == unidade.id,
                func.rtrim(CursoSugeridoDB.url, "/") == url.rstrip("/"),
            )
        )
        self.s.flush()
        return CursoSeed.model_validate({"slug": db.slug, "nome": db.nome, "url": url})

    def atualizar_curso(
        self,
        unidade_slug: str,
        curso_slug: str,
        *,
        nome: str | None = None,
        url: str | None = None,
        ativo: bool | None = None,
    ) -> CursoSeed | None:
        db = self.curso_existente(unidade_slug, curso_slug)
        if db is None:
            return None
        if url is not None:
            self._conferir_pagina(db.unidade, url, ignorar_id=db.id)
            db.pagina_url = url
        if nome is not None:
            db.nome = nome
        if ativo is not None:
            db.ativo = ativo
        self.s.flush()
        return CursoSeed.model_validate(
            {"slug": db.slug, "nome": db.nome, "url": db.pagina_url or db.unidade.site_url,
             "ativo": db.ativo}
        )  # fmt: skip


class SugestaoRepo:
    """Cursos vistos no menu do site e não cadastrados (o crawler grava; o admin decide)."""

    def __init__(self, s: Session):
        self.s = s

    def registrar(self, unidade_slug: str, achados: dict[str, str], agora: datetime) -> int:
        """Grava ou renova cada sugestão; ignora as já cadastradas e as que o admin dispensou."""
        unidade = CatalogoRepo(self.s).unidade(unidade_slug)
        if unidade is None or not achados:
            return 0
        cadastradas = {(c.pagina_url or "").rstrip("/") for c in unidade.cursos}
        existentes = {
            s.url.rstrip("/"): s
            for s in self.s.scalars(
                select(CursoSugeridoDB).where(CursoSugeridoDB.unidade_id == unidade.id)
            )
        }
        novas = 0
        for url, nome in achados.items():
            chave = url.rstrip("/")
            if chave in cadastradas:
                continue
            if chave in existentes:
                existentes[chave].visto_em = agora
                continue
            self.s.add(
                CursoSugeridoDB(
                    unidade_id=unidade.id, nome=nome[:200], url=url[:500], visto_em=agora,
                    ignorado=False,
                )
            )  # fmt: skip
            novas += 1
        self.s.flush()
        return novas

    def listar(self) -> list[SugestaoCurso]:
        q = (
            select(CursoSugeridoDB)
            .options(joinedload(CursoSugeridoDB.unidade))
            .where(CursoSugeridoDB.ignorado.is_(False))
            .order_by(CursoSugeridoDB.visto_em.desc(), CursoSugeridoDB.id)
        )
        return [
            SugestaoCurso(
                id=s.id, unidade_slug=s.unidade.slug, nome=s.nome, url=s.url,  # type: ignore[arg-type]
                visto_em=s.visto_em if s.visto_em.tzinfo else s.visto_em.replace(tzinfo=UTC),
            )
            for s in self.s.scalars(q)
        ]  # fmt: skip

    def ignorar(self, sugestao_id: int) -> bool:
        db = self.s.get(CursoSugeridoDB, sugestao_id)
        if db is None:
            return False
        db.ignorado = True
        self.s.flush()
        return True


@dataclass
class ResultadoBusca:
    ppc: PPCEncontrado
    trechos: list[Trecho]
    relevancia: float


def _mesmo_texto(a: str | None, b: str | None) -> bool:
    """Ignora espaços e quebras, que mudam quando o PDF é regerado. Sem texto, não dá para dizer."""
    normal_a, normal_b = " ".join((a or "").split()), " ".join((b or "").split())
    return bool(normal_a) and normal_a == normal_b


def _limpar_texto(texto: str | None) -> str | None:
    """O Postgres não aceita o caractere NUL em colunas de texto; alguns PDFs o trazem."""
    return texto.replace("\x00", "") if texto else None


OrdemBusca = Literal["relevancia", "recentes", "unidade"]


def _posicao_no_documento():
    """Número de cada versão no histórico do seu documento e quantas o documento tem.

    Documento = mesmo curso, tipo e link de origem, como no histórico da tela; upload não tem
    link, então cada um é um documento próprio. A última versão de um documento é a vigente.
    """
    documento = func.coalesce(PPCVersaoDB.arquivo_url, literal("upload:") + PPCVersaoDB.sha256)
    grupo = (PPCVersaoDB.curso_id, PPCVersaoDB.tipo_documento, documento)
    return select(
        PPCVersaoDB.id.label("versao_id"),
        func.row_number()
        .over(partition_by=grupo, order_by=(PPCVersaoDB.coletado_em, PPCVersaoDB.id))
        .label("numero"),
        func.count().over(partition_by=grupo).label("total"),
    ).subquery("posicao")


class VersaoRepo:
    def __init__(self, s: Session):
        self.s = s
        self.catalogo = CatalogoRepo(s)

    def _consulta(self, unidade_slug: str | None = None, curso_slug: str | None = None):
        """Versões com a posição no documento: cada linha é (versão, número, total)."""
        self._posicao = posicao = _posicao_no_documento()
        q = (
            select(PPCVersaoDB, posicao.c.numero, posicao.c.total)
            .join(posicao, posicao.c.versao_id == PPCVersaoDB.id)
            .join(PPCVersaoDB.curso)
            .join(CursoDB.unidade)
            .options(joinedload(PPCVersaoDB.curso).joinedload(CursoDB.unidade))
        )
        if unidade_slug:
            q = q.where(UnidadeDB.slug == unidade_slug)
        if curso_slug:
            q = q.where(CursoDB.slug == curso_slug)
        return q

    def sha_conhecido(self, unidade_slug: str, curso_slug: str, sha256: str) -> bool:
        q = self._consulta(unidade_slug, curso_slug).where(PPCVersaoDB.sha256 == sha256)
        return self.s.scalar(q.limit(1)) is not None

    def _anterior_do_documento(self, curso_id: int, ppc: PPCEncontrado):
        """Última versão do mesmo documento: mesmo link de origem, como no histórico da tela.
        Upload não tem link, então cada um conta como documento próprio."""
        if ppc.arquivo_url is None:
            return None
        q = select(PPCVersaoDB.texto).where(
            PPCVersaoDB.curso_id == curso_id,
            PPCVersaoDB.tipo_documento == ppc.tipo_documento,
            PPCVersaoDB.arquivo_url == str(ppc.arquivo_url),
        )
        q = q.order_by(PPCVersaoDB.coletado_em.desc(), PPCVersaoDB.id.desc()).limit(1)
        return self.s.execute(q).first()

    def registrar(
        self,
        ppc: PPCEncontrado,
        texto: str | None = None,
        enviado_por_id: int | None = None,
        *,
        notificar: bool = True,
    ) -> PPCEncontrado:
        """Grava a versão. Se o conteúdo mudou, ela entra na fila de avisos na mesma transação."""
        curso = self.catalogo.curso(
            ppc.unidade_slug, ppc.curso_slug, ppc.curso_nome, str(ppc.pagina_url)
        )
        texto = _limpar_texto(texto)
        anterior = self._anterior_do_documento(curso.id, ppc)
        so_arquivo_mudou = anterior is not None and _mesmo_texto(anterior.texto, texto)
        versao = PPCVersaoDB(
            curso=curso, tipo_documento=ppc.tipo_documento, origem=ppc.origem,
            sha256=ppc.sha256, formato=ppc.formato, tamanho_bytes=ppc.tamanho_bytes,
            chave_arquivo=ppc.caminho_local, chave_texto=ppc.caminho_texto,
            paginas=ppc.paginas, precisa_ocr=ppc.precisa_ocr,
            pagina_url=str(ppc.pagina_url),
            arquivo_url=str(ppc.arquivo_url) if ppc.arquivo_url else None,
            titulo_link=ppc.titulo_link, coletado_em=ppc.coletado_em,
            texto=texto, enviado_por_id=enviado_por_id, so_arquivo_mudou=so_arquivo_mudou,
        )  # fmt: skip
        self.s.add(versao)
        if notificar and not so_arquivo_mudou:
            self.s.add(
                NotificacaoDB(
                    versao=versao, documento_novo=anterior is None, criada_em=ppc.coletado_em
                )
            )
        self.s.flush()
        return ppc.model_copy(update={"so_arquivo_mudou": so_arquivo_mudou})

    def sem_texto_indexado(self) -> list[tuple[int, str]]:
        """(id, chave_texto) das versões com texto no storage mas não no banco."""
        q = select(PPCVersaoDB.id, PPCVersaoDB.chave_texto).where(
            PPCVersaoDB.texto.is_(None), PPCVersaoDB.chave_texto.is_not(None)
        )
        return [(i, c) for i, c in self.s.execute(q.order_by(PPCVersaoDB.id)) if c]

    def definir_texto(self, versao_id: int, texto: str) -> None:
        self.s.execute(
            update(PPCVersaoDB)
            .where(PPCVersaoDB.id == versao_id)
            .values(texto=_limpar_texto(texto) or "")
        )

    def buscar_no_texto(
        self,
        consulta: str,
        *,
        unidade_slug: str | None = None,
        curso_slug: str | None = None,
        tipo: TipoDocumento | None = None,
        desde: datetime | None = None,
        so_vigentes: bool = False,
        ordem: OrdemBusca = "relevancia",
        limite: int = 20,
        deslocamento: int = 0,
    ) -> list[ResultadoBusca]:
        """Versões cujo título ou texto combinam com a consulta, da mais relevante para a menos.

        Aceita a sintaxe de busca na web: "frase exata", -excluir, termo1 or termo2.
        """
        base = self._consulta(unidade_slug, curso_slug)
        if tipo:
            base = base.where(PPCVersaoDB.tipo_documento == tipo)
        if desde:
            base = base.where(PPCVersaoDB.coletado_em >= desde)
        if so_vigentes:
            base = base.where(self._posicao.c.numero == self._posicao.c.total)
        if self.s.get_bind().dialect.name == "postgresql":
            return self._buscar_postgres(base, consulta, ordem, limite, deslocamento)
        return self._buscar_simples(base, consulta, ordem, limite, deslocamento)

    def _buscar_postgres(
        self,
        base: "Select[PPCVersaoDB, Any, Any]",
        consulta: str,
        ordem: OrdemBusca,
        limite: int,
        deslocamento: int,
    ) -> list[ResultadoBusca]:
        pergunta = func.websearch_to_tsquery(CONFIG_BUSCA, consulta)
        vetor = vetor_busca()
        relevancia = func.ts_rank_cd(vetor, pergunta).label("relevancia")
        conteudo = func.coalesce(PPCVersaoDB.texto, PPCVersaoDB.titulo_link)
        headline = func.ts_headline(CONFIG_BUSCA, conteudo, pergunta, OPCOES_HEADLINE)
        criterio = {
            "relevancia": (relevancia.desc(), PPCVersaoDB.coletado_em.desc()),
            "recentes": (PPCVersaoDB.coletado_em.desc(), relevancia.desc()),
            "unidade": (UnidadeDB.nome, CursoDB.nome, PPCVersaoDB.coletado_em.desc()),
        }[ordem]
        q = (
            base.add_columns(relevancia, headline.label("headline"))
            .where(vetor.op("@@")(pergunta))
            .order_by(*criterio, PPCVersaoDB.id.desc())
            .offset(deslocamento)
            .limit(limite)
        )
        return [
            ResultadoBusca(_para_ppc(v, n, t), trechos_do_headline(h or ""), float(r))
            for v, n, t, r, h in self.s.execute(q)
        ]

    def _buscar_simples(
        self,
        base: "Select[PPCVersaoDB, Any, Any]",
        consulta: str,
        ordem: OrdemBusca,
        limite: int,
        deslocamento: int,
    ) -> list[ResultadoBusca]:
        resultados = []
        for v, n, t in self.s.execute(base.options(undefer(PPCVersaoDB.texto))):
            achado = buscar_simples(f"{v.titulo_link}\n\n{v.texto or ''}", consulta)
            if achado:
                resultados.append(ResultadoBusca(_para_ppc(v, n, t), achado[1], achado[0]))
        if ordem == "unidade":
            unidades = {u.slug: u.nome for u in CatalogoRepo(self.s).listar()}
            resultados.sort(key=lambda r: r.ppc.coletado_em, reverse=True)
            resultados.sort(key=lambda r: (unidades.get(r.ppc.unidade_slug, ""), r.ppc.curso_nome))
        elif ordem == "recentes":
            resultados.sort(key=lambda r: (r.ppc.coletado_em, r.relevancia), reverse=True)
        else:
            resultados.sort(key=lambda r: (r.relevancia, r.ppc.coletado_em), reverse=True)
        return resultados[deslocamento : deslocamento + limite]

    def listar(
        self,
        unidade_slug: str | None = None,
        curso_slug: str | None = None,
        *,
        limite: int | None = None,
        deslocamento: int = 0,
    ) -> list[PPCEncontrado]:
        q = self._consulta(unidade_slug, curso_slug).order_by(
            PPCVersaoDB.coletado_em.desc(), PPCVersaoDB.id.desc()
        )
        q = q.offset(deslocamento).limit(limite)
        return [_para_ppc(v, n, t) for v, n, t in self.s.execute(q)]

    def buscar(self, unidade_slug: str, curso_slug: str, sha256: str) -> PPCEncontrado | None:
        q = self._consulta(unidade_slug, curso_slug).where(PPCVersaoDB.sha256 == sha256)
        linha = self.s.execute(q).first()
        return _para_ppc(*linha) if linha else None


@dataclass
class VersaoNotificavel:
    id: int  # da linha em `notificacao`
    ppc: PPCEncontrado
    documento_novo: bool


class NotificacaoRepo:
    def __init__(self, s: Session):
        self.s = s

    def pendentes(self, limite: int) -> list[VersaoNotificavel]:
        """Trava as linhas devolvidas: outra execução ao mesmo tempo pega as seguintes."""
        q = (
            select(NotificacaoDB)
            .where(NotificacaoDB.enviada_em.is_(None))
            .order_by(NotificacaoDB.id)
            .limit(limite)
            .with_for_update(skip_locked=True)
        )
        return [
            VersaoNotificavel(n.id, _para_ppc(n.versao), n.documento_novo)
            for n in self.s.scalars(q)
        ]

    def marcar_enviadas(self, ids: list[int], agora: datetime) -> None:
        self.s.execute(
            update(NotificacaoDB)
            .where(NotificacaoDB.id.in_(ids))
            .values(enviada_em=agora, erro=None)
        )

    def marcar_erro(self, ids: list[int], erro: str) -> None:
        self.s.execute(update(NotificacaoDB).where(NotificacaoDB.id.in_(ids)).values(erro=erro))


class ColetaRepo:
    def __init__(self, s: Session):
        self.s = s
        self.catalogo = CatalogoRepo(s)

    def registrar(self, coleta: Coleta) -> None:
        unidade = self.catalogo.unidade(coleta.unidade_slug)
        if unidade is None:
            raise UnidadeDesconhecida(f"unidade '{coleta.unidade_slug}' não está no banco")
        curso = None
        if coleta.curso_slug != SEM_CURSO:
            pagina = coleta.detalhe.get("pagina_url")
            curso = self.catalogo.curso(
                coleta.unidade_slug, coleta.curso_slug, coleta.curso_nome,
                str(pagina) if pagina else None,
            )  # fmt: skip
        self.s.add(
            ColetaDB(
                unidade_id=unidade.id, curso_id=curso.id if curso else None,
                iniciada_em=coleta.iniciada_em, status=coleta.status, detalhe=coleta.detalhe,
            )
        )  # fmt: skip
        self.s.flush()

    def ultima_rodada_por_curso(self, unidade_slug: str | None = None) -> list[Coleta]:
        """Todos os resultados da rodada mais recente de cada curso.

        Falha na home da unidade (sem curso) só entra se for mais nova que as coletas de curso.
        """
        ultima = (
            select(
                ColetaDB.unidade_id,
                ColetaDB.curso_id,
                func.max(ColetaDB.iniciada_em).label("quando"),
            )
            .group_by(ColetaDB.unidade_id, ColetaDB.curso_id)
            .subquery()
        )
        q = (
            select(ColetaDB, UnidadeDB.slug, CursoDB.slug, CursoDB.nome)
            .join(
                ultima,
                and_(
                    ColetaDB.unidade_id == ultima.c.unidade_id,
                    ColetaDB.curso_id.is_not_distinct_from(ultima.c.curso_id),
                    ColetaDB.iniciada_em == ultima.c.quando,
                ),
            )
            .join(UnidadeDB, ColetaDB.unidade_id == UnidadeDB.id)
            .outerjoin(CursoDB, ColetaDB.curso_id == CursoDB.id)
            .order_by(UnidadeDB.slug, CursoDB.slug.nulls_first(), ColetaDB.id)
        )
        if unidade_slug:
            q = q.where(UnidadeDB.slug == unidade_slug)
        linhas = self.s.execute(q).all()
        mais_nova: dict[str, datetime] = {}
        for c, u_slug, c_slug, _ in linhas:
            if c_slug is not None:
                mais_nova[u_slug] = max(c.iniciada_em, mais_nova.get(u_slug, c.iniciada_em))
        return [
            Coleta(
                unidade_slug=u_slug,
                curso_slug=c_slug or SEM_CURSO,
                curso_nome=c_nome or SEM_CURSO,
                iniciada_em=c.iniciada_em,
                status=c.status,
                detalhe=c.detalhe,
            )
            for c, u_slug, c_slug, c_nome in linhas
            if c_slug is not None or c.iniciada_em >= mais_nova.get(u_slug, c.iniciada_em)
        ]

    def ultima_rodada(self, unidade_slug: str) -> datetime | None:
        """Início da coleta mais recente da unidade (usado para não importar duas vezes)."""
        q = (
            select(func.max(ColetaDB.iniciada_em))
            .join(UnidadeDB, ColetaDB.unidade_id == UnidadeDB.id)
            .where(UnidadeDB.slug == unidade_slug)
        )
        ultima = self.s.scalar(q)
        if ultima is not None and ultima.tzinfo is None:  # SQLite não guarda o fuso
            ultima = ultima.replace(tzinfo=UTC)
        return ultima


@dataclass
class AvisosAtualizados:
    novos: list[Aviso]  # apareceram agora: geram notificação
    resolvidos: list[Aviso]


class AvisoRepo:
    def __init__(self, s: Session):
        self.s = s
        self.catalogo = CatalogoRepo(s)

    def _abertos(self, unidade_slug: str | None = None, curso_slug: str | None = None):
        q = (
            select(AvisoDB)
            .join(AvisoDB.curso)
            .join(CursoDB.unidade)
            .options(joinedload(AvisoDB.curso).joinedload(CursoDB.unidade))
            .where(AvisoDB.resolvido_em.is_(None))
            .order_by(UnidadeDB.slug, CursoDB.slug, AvisoDB.arquivo_url)
        )
        if unidade_slug:
            q = q.where(UnidadeDB.slug == unidade_slug)
        if curso_slug:
            q = q.where(CursoDB.slug == curso_slug)
        return list(self.s.scalars(q))

    def abertos(
        self, unidade_slug: str | None = None, curso_slug: str | None = None
    ) -> list[Aviso]:
        return [_para_aviso(a) for a in self._abertos(unidade_slug, curso_slug)]

    def atualizar(
        self, da_rodada: list[Aviso], cursos_lidos: set[tuple[str, str]], agora: datetime
    ) -> AvisosAtualizados:
        """Mesma regra do `data/avisos.json` da Fase 1: abre os novos, renova os que continuam
        e resolve os dos cursos lidos nesta rodada que não apareceram mais."""
        abertos = {(a.curso.unidade.slug, a.curso.slug, a.arquivo_url): a for a in self._abertos()}
        novos: list[Aviso] = []
        vistos = set()
        for aviso in da_rodada:
            chave = (aviso.unidade_slug, aviso.curso_slug, str(aviso.arquivo_url))
            vistos.add(chave)
            if chave in abertos:
                abertos[chave].visto_em = aviso.visto_em
                continue
            curso = self.catalogo.curso(aviso.unidade_slug, aviso.curso_slug, aviso.curso_nome)
            self.s.add(
                AvisoDB(
                    tipo=aviso.tipo, curso=curso, tipo_documento=aviso.tipo_documento,
                    pagina_url=str(aviso.pagina_url), arquivo_url=str(aviso.arquivo_url),
                    titulo_link=aviso.titulo_link, mensagem=aviso.mensagem,
                    detectado_em=aviso.detectado_em, visto_em=aviso.visto_em,
                )
            )  # fmt: skip
            novos.append(aviso)

        resolvidos = []
        for (u_slug, c_slug, url), db in abertos.items():
            if (u_slug, c_slug, url) not in vistos and (u_slug, c_slug) in cursos_lidos:
                db.resolvido_em = agora
                resolvidos.append(_para_aviso(db))
        self.s.flush()
        return AvisosAtualizados(novos=novos, resolvidos=resolvidos)

    def resolver_do_curso(
        self,
        unidade_slug: str,
        curso_slug: str,
        agora: datetime,
        tipo_documento: TipoDocumento | None = None,
    ) -> list[Aviso]:
        """Fecha os avisos abertos do curso (ex.: o PPC bloqueado chegou por upload manual)."""
        resolvidos = []
        for db in self._abertos(unidade_slug, curso_slug):
            if tipo_documento and db.tipo_documento != tipo_documento:
                continue
            db.resolvido_em = agora
            resolvidos.append(_para_aviso(db))
        self.s.flush()
        return resolvidos


def _para_ppc(v: PPCVersaoDB, numero: int | None = None, total: int | None = None) -> PPCEncontrado:
    return PPCEncontrado.model_validate(
        {
            "numero_versao": numero,
            "vigente": None if numero is None else numero == total,
            "unidade_slug": v.curso.unidade.slug,
            "curso_slug": v.curso.slug,
            "curso_nome": v.curso.nome,
            "tipo_documento": v.tipo_documento,
            "origem": v.origem,
            "pagina_url": v.pagina_url or v.curso.pagina_url or v.curso.unidade.site_url,
            "arquivo_url": v.arquivo_url,
            "titulo_link": v.titulo_link,
            "formato": v.formato,
            "sha256": v.sha256,
            "caminho_local": v.chave_arquivo,
            "caminho_texto": v.chave_texto,
            "tamanho_bytes": v.tamanho_bytes,
            "paginas": v.paginas,
            "precisa_ocr": v.precisa_ocr,
            "so_arquivo_mudou": v.so_arquivo_mudou,
            "coletado_em": v.coletado_em,
        }
    )


def _para_aviso(a: AvisoDB) -> Aviso:
    return Aviso.model_validate(
        {
            "tipo": a.tipo,
            "unidade_slug": a.curso.unidade.slug,
            "curso_slug": a.curso.slug,
            "curso_nome": a.curso.nome,
            "tipo_documento": a.tipo_documento,
            "pagina_url": a.pagina_url,
            "arquivo_url": a.arquivo_url,
            "titulo_link": a.titulo_link,
            "mensagem": a.mensagem,
            "detectado_em": a.detectado_em,
            "visto_em": a.visto_em,
        }
    )


__all__ = [
    "slug_de",
    "UnidadeJaExiste",
    "SugestaoRepo",
    "PaginaForaDoSite",
    "CursoJaExiste",
    "AvisoRepo",
    "AvisosAtualizados",
    "CatalogoRepo",
    "ColetaJaPedida",
    "ColetaRepo",
    "EmailJaCadastrado",
    "ExecucaoRepo",
    "NotificacaoRepo",
    "OrdemBusca",
    "SEM_CURSO",
    "SessaoLoginRepo",
    "UnidadeDesconhecida",
    "UltimoAdmin",
    "UnidadeObrigatoria",
    "UsuarioRepo",
    "VersaoNotificavel",
    "VersaoRepo",
    "resumo_da_rodada",
]
