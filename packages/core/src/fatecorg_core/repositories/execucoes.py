"""Fila e registro das rodadas do crawler (tabela `execucao`)."""

from collections import Counter
from collections.abc import Iterable
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from fatecorg_core.db import ExecucaoDB, UnidadeDB
from fatecorg_core.domain import (
    Coleta,
    Execucao,
    OrigemExecucao,
    SituacaoExecucao,
    StatusColeta,
)

ATIVAS = (SituacaoExecucao.PENDENTE, SituacaoExecucao.EM_ANDAMENTO)
# Uma rodada de todas as unidades leva menos de um minuto; duas horas sem terminar é queda
TEMPO_MAXIMO = timedelta(hours=2)
# Trava do Postgres que enfileira os pedidos: sem ela, "todas" e uma unidade pedidas no mesmo
# instante passavam as duas pela checagem (achado B-5 da rodada 2)
TRAVA_PEDIDOS = 0x46617465  # "Fate"


class ColetaJaPedida(Exception):
    """Já há uma coleta esperando ou em andamento que cobre o que foi pedido."""


def _utc(momento: datetime | None) -> datetime | None:
    if momento is None or momento.tzinfo:
        return momento
    return momento.replace(tzinfo=UTC)  # SQLite (testes) não guarda o fuso


def _para_execucao(e: ExecucaoDB) -> Execucao:
    return Execucao(
        id=e.id,
        origem=e.origem,
        unidade_slug=e.unidade.slug if e.unidade else None,
        pedida_por=e.pedida_por.nome if e.pedida_por else None,
        pedida_em=_utc(e.pedida_em),  # type: ignore[arg-type]
        iniciada_em=_utc(e.iniciada_em),
        terminada_em=_utc(e.terminada_em),
        situacao=e.situacao,
        cursos_lidos=e.cursos_lidos,
        versoes_novas=e.versoes_novas,
        falhas=e.falhas,
        mensagem=e.mensagem,
    )


def resumo_da_rodada(coletas: Iterable[Coleta]) -> dict[str, int]:
    """Cursos cuja página foi lida, versões novas baixadas e páginas que não responderam."""
    lista = list(coletas)
    status = Counter(c.status for c in lista)
    lidos = {
        (c.unidade_slug, c.curso_slug)
        for c in lista
        if c.status is not StatusColeta.ERRO_HTTP and c.curso_slug != "-"
    }
    return {
        "cursos_lidos": len(lidos),
        "versoes_novas": status[StatusColeta.NOVO_PPC],
        "falhas": status[StatusColeta.ERRO_HTTP],
    }


class ExecucaoRepo:
    def __init__(self, s: Session):
        self.s = s

    def _consulta(self):
        return select(ExecucaoDB).options(
            joinedload(ExecucaoDB.unidade), joinedload(ExecucaoDB.pedida_por)
        )

    def _unidade_id(self, slug: str | None) -> int | None:
        if slug is None:
            return None
        unidade_id = self.s.scalar(select(UnidadeDB.id).where(UnidadeDB.slug == slug))
        if unidade_id is None:
            raise LookupError(f"unidade '{slug}' não está no banco")
        return unidade_id

    def _ha_ativa(self, unidade_id: int | None) -> bool:
        """Uma de todas cobre qualquer unidade, e pedir todas exige que nada esteja ativo."""
        ativas = select(ExecucaoDB.id).where(ExecucaoDB.situacao.in_(ATIVAS))
        if unidade_id is not None:
            ativas = ativas.where(
                or_(ExecucaoDB.unidade_id.is_(None), ExecucaoDB.unidade_id == unidade_id)
            )
        return self.s.scalar(ativas.limit(1)) is not None

    def pedir(self, unidade_slug: str | None, usuario_id: int | None, agora: datetime) -> Execucao:
        """Pedido do site. Recusa se já houver uma coleta ativa que cubra o mesmo escopo:
        uma de todas cobre qualquer unidade, e pedir todas exige que nada esteja ativo."""
        unidade_id = self._unidade_id(unidade_slug)
        if self.s.get_bind().dialect.name == "postgresql":
            self.s.execute(select(func.pg_advisory_xact_lock(TRAVA_PEDIDOS)))  # solta no commit
        self.interromper_antigas(agora)  # uma rodada que travou não bloqueia pedidos novos
        if self._ha_ativa(unidade_id):
            raise ColetaJaPedida(unidade_slug or "todas")
        db = ExecucaoDB(
            origem=OrigemExecucao.SITE,
            unidade_id=unidade_id,
            pedida_por_id=usuario_id,
            pedida_em=agora,
            situacao=SituacaoExecucao.PENDENTE,
            cursos_lidos=0,
            versoes_novas=0,
            falhas=0,
        )
        try:
            with self.s.begin_nested():  # o índice único parcial é a segunda barreira
                self.s.add(db)
                self.s.flush()
        except IntegrityError:
            raise ColetaJaPedida(unidade_slug or "todas") from None
        return _para_execucao(db)

    def iniciar(self, origem: OrigemExecucao, unidade_slug: str | None, agora: datetime) -> int:
        """Rodada que começa já em andamento (agendada ou pelo terminal)."""
        db = ExecucaoDB(
            origem=origem,
            unidade_id=self._unidade_id(unidade_slug),
            pedida_em=agora,
            iniciada_em=agora,
            situacao=SituacaoExecucao.EM_ANDAMENTO,
            cursos_lidos=0,
            versoes_novas=0,
            falhas=0,
        )
        self.s.add(db)
        self.s.flush()
        return db.id

    def pegar_proxima(self, agora: datetime) -> Execucao | None:
        """O pedido mais antigo, se nenhuma rodada estiver em andamento (uma de cada vez, para
        não visitar os sites em dobro). Dois workers juntos não pegam o mesmo pedido."""
        self.interromper_antigas(agora)
        andamento = select(ExecucaoDB.id).where(
            ExecucaoDB.situacao == SituacaoExecucao.EM_ANDAMENTO
        )
        if self.s.scalar(andamento.limit(1)) is not None:
            return None
        q = (
            select(ExecucaoDB)
            .where(ExecucaoDB.situacao == SituacaoExecucao.PENDENTE)
            .order_by(ExecucaoDB.pedida_em, ExecucaoDB.id)
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        db = self.s.scalar(q)
        if db is None:
            return None
        db.situacao, db.iniciada_em = SituacaoExecucao.EM_ANDAMENTO, agora
        self.s.flush()
        return _para_execucao(db)

    def terminar(
        self, execucao_id: int, agora: datetime, coletas: Iterable[Coleta], erro: str | None = None
    ) -> None:
        resumo = resumo_da_rodada(coletas)
        nada_lido = resumo["cursos_lidos"] == 0 and resumo["falhas"] > 0
        falhou = erro is not None or nada_lido
        mensagem = erro or ("nenhuma página respondeu" if nada_lido else None)
        self.s.execute(
            update(ExecucaoDB)
            .where(ExecucaoDB.id == execucao_id)
            .values(
                terminada_em=agora,
                situacao=SituacaoExecucao.FALHA if falhou else SituacaoExecucao.CONCLUIDA,
                mensagem=mensagem[:300] if mensagem else None,
                **resumo,
            )
        )

    def interromper_antigas(self, agora: datetime) -> int:
        """Rodadas em andamento há mais de duas horas: o processo caiu. Liberam a fila."""
        r = self.s.execute(
            update(ExecucaoDB)
            .where(
                ExecucaoDB.situacao == SituacaoExecucao.EM_ANDAMENTO,
                ExecucaoDB.iniciada_em < agora - TEMPO_MAXIMO,
            )
            .values(
                situacao=SituacaoExecucao.FALHA,
                terminada_em=agora,
                mensagem="interrompida: o crawler parou no meio da rodada",
            )
        )
        return r.rowcount  # type: ignore[attr-defined]

    def listar(self, limite: int = 20) -> list[Execucao]:
        q = self._consulta().order_by(ExecucaoDB.pedida_em.desc(), ExecucaoDB.id.desc())
        return [_para_execucao(e) for e in self.s.scalars(q.limit(limite))]

    def ativas(self) -> list[Execucao]:
        q = self._consulta().where(ExecucaoDB.situacao.in_(ATIVAS))
        return [_para_execucao(e) for e in self.s.scalars(q)]
