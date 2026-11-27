"""Tabelas do banco (SQLAlchemy). Espelham as entidades de `domain/models.py`.

Mudou uma tabela? Gere a migration: `make migration M="descrição"` e revise o arquivo gerado.
Os testes rodam em SQLite; por isso o JSONB e os índices parciais têm variante genérica.
"""

from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import (
    JSON,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    MetaData,
    String,
    Text,
    UniqueConstraint,
    false,
    func,
    literal_column,
    text,
    true,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from fatecorg_core.domain import (
    OrigemExecucao,
    OrigemVersao,
    Perfil,
    Plataforma,
    SituacaoExecucao,
    StatusColeta,
    TipoAviso,
    TipoDocumento,
)

# Nomes previsíveis para constraints: o Alembic consegue renomear e remover sem adivinhar
NOMES = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}

Json = JSON().with_variant(JSONB(), "postgresql")
# Configuração de busca em português sem acento, criada na migration 0002 (unaccent + stemmer)
CONFIG_BUSCA = literal_column("'fatecorg_pt'::regconfig")
Momento = DateTime(timezone=True)


def _enum[E: StrEnum](tipo: type[E], nome: str) -> Enum:
    """Enum guardado como texto com CHECK (não cria tipo nativo no Postgres)."""
    return Enum(
        tipo,
        name=nome,
        native_enum=False,
        create_constraint=True,
        length=32,
        values_callable=lambda e: [m.value for m in e],
    )


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NOMES)


class UnidadeDB(Base):
    __tablename__ = "unidade"

    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(64), unique=True)
    nome: Mapped[str] = mapped_column(String(200))
    cidade: Mapped[str] = mapped_column(String(100))
    site_url: Mapped[str] = mapped_column(String(500))
    plataforma: Mapped[Plataforma] = mapped_column(_enum(Plataforma, "plataforma"))
    ativa: Mapped[bool] = mapped_column(default=True)
    criada_em: Mapped[datetime] = mapped_column(Momento, server_default=func.now())

    cursos: Mapped[list["CursoDB"]] = relationship(back_populates="unidade")


class CursoDB(Base):
    __tablename__ = "curso"
    __table_args__ = (UniqueConstraint("unidade_id", "slug"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    unidade_id: Mapped[int] = mapped_column(ForeignKey("unidade.id", ondelete="CASCADE"))
    slug: Mapped[str] = mapped_column(String(100))
    nome: Mapped[str] = mapped_column(String(200))
    pagina_url: Mapped[str | None] = mapped_column(String(500))
    # Inativo: o crawler não visita; versões e coletas antigas continuam
    ativo: Mapped[bool] = mapped_column(default=True, server_default=true())

    unidade: Mapped[UnidadeDB] = relationship(back_populates="cursos")
    versoes: Mapped[list["PPCVersaoDB"]] = relationship(back_populates="curso")


class PPCVersaoDB(Base):
    """Uma versão de documento curricular. Identidade: (curso, sha256), como no dedup da Fase 1."""

    __tablename__ = "ppc_versao"
    __table_args__ = (UniqueConstraint("curso_id", "sha256"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    curso_id: Mapped[int] = mapped_column(ForeignKey("curso.id", ondelete="CASCADE"), index=True)
    tipo_documento: Mapped[TipoDocumento] = mapped_column(_enum(TipoDocumento, "tipo_documento"))
    origem: Mapped[OrigemVersao] = mapped_column(
        _enum(OrigemVersao, "origem"), default=OrigemVersao.CRAWLER
    )
    sha256: Mapped[str] = mapped_column(String(64))
    formato: Mapped[str] = mapped_column(String(10))
    tamanho_bytes: Mapped[int]
    # Mesma chave no Garage e em data/: ppcs/<unidade>/<curso>/<sha256>.<formato>
    chave_arquivo: Mapped[str] = mapped_column(String(300))
    chave_texto: Mapped[str | None] = mapped_column(String(300))
    paginas: Mapped[int | None]
    precisa_ocr: Mapped[bool] = mapped_column(default=False)
    pagina_url: Mapped[str | None] = mapped_column(String(500))
    arquivo_url: Mapped[str | None] = mapped_column(String(500))
    titulo_link: Mapped[str] = mapped_column(String(200), default="")
    # Texto extraído (o mesmo de `chave_texto`), para a busca full-text. Nulo em zip, doc etc.
    texto: Mapped[str | None] = mapped_column(Text, deferred=True)
    # Campos específicos do PPC: vazio até o grupo e a parceira definirem (docs/decisoes.md)
    campos: Mapped[dict[str, Any]] = mapped_column(Json, default=dict)
    coletado_em: Mapped[datetime] = mapped_column(Momento)
    # Texto igual ao da versão anterior do mesmo documento (só o PDF foi regerado): não gera aviso
    so_arquivo_mudou: Mapped[bool] = mapped_column(default=False, server_default=false())
    # Quem fez o upload manual (achado A-7). Nulo nas versões do crawler. Não sai na API pública.
    enviado_por_id: Mapped[int | None] = mapped_column(
        ForeignKey("usuario.id", ondelete="SET NULL")
    )

    curso: Mapped[CursoDB] = relationship(back_populates="versoes")


def vetor_busca():
    """Expressão do índice de busca. A consulta precisa usar exatamente a mesma expressão."""
    conteudo = (
        func.coalesce(PPCVersaoDB.titulo_link, "") + " " + func.coalesce(PPCVersaoDB.texto, "")
    )
    return func.to_tsvector(CONFIG_BUSCA, conteudo)


# Índice GIN só no Postgres; no SQLite (testes) a busca é feita em Python (fatecorg_core.busca)
Index("ix_ppc_versao_busca", vetor_busca(), postgresql_using="gin").ddl_if(dialect="postgresql")


class UsuarioDB(Base):
    __tablename__ = "usuario"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(254), unique=True)
    nome: Mapped[str] = mapped_column(String(200))
    senha_hash: Mapped[str] = mapped_column(String(255))
    perfil: Mapped[Perfil] = mapped_column(_enum(Perfil, "perfil"))
    # Obrigatória para coordenador (conferido no repositório); nula para admin do polo
    unidade_id: Mapped[int | None] = mapped_column(ForeignKey("unidade.id", ondelete="SET NULL"))
    ativo: Mapped[bool] = mapped_column(default=True)
    falhas_login: Mapped[int] = mapped_column(default=0)
    trocar_senha: Mapped[bool] = mapped_column(default=False, server_default=false())
    bloqueado_ate: Mapped[datetime | None] = mapped_column(Momento)
    # Tokens de acesso emitidos antes disto não valem mais (a senha mudou)
    sessoes_desde: Mapped[datetime | None] = mapped_column(Momento)
    criado_em: Mapped[datetime] = mapped_column(Momento, server_default=func.now())

    unidade: Mapped[UnidadeDB | None] = relationship()


class SessaoLoginDB(Base):
    """Refresh token aberto. Guarda só o SHA-256: um vazamento do banco não abre sessões."""

    __tablename__ = "sessao_login"

    id: Mapped[int] = mapped_column(primary_key=True)
    usuario_id: Mapped[int] = mapped_column(
        ForeignKey("usuario.id", ondelete="CASCADE"), index=True
    )
    token_sha256: Mapped[str] = mapped_column(String(64), unique=True)
    criada_em: Mapped[datetime] = mapped_column(Momento)
    expira_em: Mapped[datetime] = mapped_column(Momento)
    # Preenchida quando o token é trocado por outro; reapresentar depois disso indica roubo
    girada_em: Mapped[datetime | None] = mapped_column(Momento)


class NotificacaoDB(Base):
    """Versão a ser avisada por e-mail. Gravada junto com a versão; `enviada_em` nula = pendente."""

    __tablename__ = "notificacao"

    id: Mapped[int] = mapped_column(primary_key=True)
    ppc_versao_id: Mapped[int] = mapped_column(
        ForeignKey("ppc_versao.id", ondelete="CASCADE"), unique=True
    )
    documento_novo: Mapped[bool]
    criada_em: Mapped[datetime] = mapped_column(Momento)
    enviada_em: Mapped[datetime | None] = mapped_column(Momento)
    erro: Mapped[str | None] = mapped_column(String(100))

    versao: Mapped[PPCVersaoDB] = relationship()


class ColetaDB(Base):
    """Log das rodadas. `curso_id` é nulo quando a falha foi na home da unidade."""

    __tablename__ = "coleta"

    id: Mapped[int] = mapped_column(primary_key=True)
    unidade_id: Mapped[int] = mapped_column(ForeignKey("unidade.id", ondelete="CASCADE"))
    curso_id: Mapped[int | None] = mapped_column(ForeignKey("curso.id", ondelete="CASCADE"))
    iniciada_em: Mapped[datetime] = mapped_column(Momento, index=True)
    status: Mapped[StatusColeta] = mapped_column(_enum(StatusColeta, "status_coleta"))
    detalhe: Mapped[dict[str, Any]] = mapped_column(Json, default=dict)


class CursoSugeridoDB(Base):
    """Curso visto no menu do site e ainda não cadastrado. Cadastrar ou ignorar tira da lista."""

    __tablename__ = "curso_sugerido"
    __table_args__ = (UniqueConstraint("unidade_id", "url"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    unidade_id: Mapped[int] = mapped_column(ForeignKey("unidade.id", ondelete="CASCADE"))
    nome: Mapped[str] = mapped_column(String(200))
    url: Mapped[str] = mapped_column(String(500))
    visto_em: Mapped[datetime] = mapped_column(Momento)
    ignorado: Mapped[bool] = mapped_column(default=False)

    unidade: Mapped[UnidadeDB] = relationship()


class ExecucaoDB(Base):
    """Rodada do crawler. Os pedidos do site entram como `pendente` e o worker os atende."""

    __tablename__ = "execucao"
    __table_args__ = (
        # Só um pedido esperando por escopo (uma unidade, ou "todas" com unidade_id nulo)
        Index(
            "uq_execucao_pendente",
            func.coalesce(literal_column("unidade_id"), 0),
            unique=True,
            postgresql_where=text("situacao = 'pendente'"),
            sqlite_where=text("situacao = 'pendente'"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    origem: Mapped[OrigemExecucao] = mapped_column(_enum(OrigemExecucao, "origem_execucao"))
    unidade_id: Mapped[int | None] = mapped_column(ForeignKey("unidade.id", ondelete="CASCADE"))
    pedida_por_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id", ondelete="SET NULL"))
    pedida_em: Mapped[datetime] = mapped_column(Momento)
    iniciada_em: Mapped[datetime | None] = mapped_column(Momento)
    terminada_em: Mapped[datetime | None] = mapped_column(Momento)
    situacao: Mapped[SituacaoExecucao] = mapped_column(
        _enum(SituacaoExecucao, "situacao_execucao"), index=True
    )
    cursos_lidos: Mapped[int] = mapped_column(default=0)
    versoes_novas: Mapped[int] = mapped_column(default=0)
    falhas: Mapped[int] = mapped_column(default=0)
    mensagem: Mapped[str | None] = mapped_column(String(300))

    unidade: Mapped[UnidadeDB | None] = relationship()
    pedida_por: Mapped["UsuarioDB | None"] = relationship()


class AvisoDB(Base):
    """Aviso para o front-end. Depois de resolvido (`resolvido_em`) fica no banco como histórico."""

    __tablename__ = "aviso"
    __table_args__ = (
        # Só um aviso aberto por documento; os resolvidos podem se repetir
        Index(
            "uq_aviso_aberto",
            "curso_id",
            "arquivo_url",
            unique=True,
            postgresql_where=text("resolvido_em IS NULL"),
            sqlite_where=text("resolvido_em IS NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    tipo: Mapped[TipoAviso] = mapped_column(_enum(TipoAviso, "tipo_aviso"))
    curso_id: Mapped[int] = mapped_column(ForeignKey("curso.id", ondelete="CASCADE"))
    tipo_documento: Mapped[TipoDocumento] = mapped_column(_enum(TipoDocumento, "tipo_documento"))
    pagina_url: Mapped[str] = mapped_column(String(500))
    arquivo_url: Mapped[str] = mapped_column(String(500))
    titulo_link: Mapped[str] = mapped_column(String(200), default="")
    mensagem: Mapped[str] = mapped_column(String(1000))
    detectado_em: Mapped[datetime] = mapped_column(Momento)
    visto_em: Mapped[datetime] = mapped_column(Momento)
    resolvido_em: Mapped[datetime | None] = mapped_column(Momento)

    curso: Mapped[CursoDB] = relationship()
