"""execução do crawler

Cada rodada vira uma linha em `execucao`: as agendadas, as do terminal e as pedidas pelo site
(admin do polo, botão "Coletar agora"). Os pedidos do site entram como `pendente` e o worker
(`fatecorg-crawler atender`) os atende. Um índice único parcial deixa só um pedido esperando por
escopo (cada unidade, ou todas).

Revision ID: 0005
Revises: 0004
Create Date: 2026-11-21 21:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _enum(nome: str, *valores: str) -> sa.Enum:
    return sa.Enum(*valores, name=nome, native_enum=False, create_constraint=True, length=32)


def upgrade() -> None:
    op.create_table(
        "execucao",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column(
            "origem", _enum("origem_execucao", "agendada", "terminal", "site"), nullable=False
        ),
        sa.Column("unidade_id", sa.Integer(), nullable=True),
        sa.Column("pedida_por_id", sa.Integer(), nullable=True),
        sa.Column("pedida_em", sa.DateTime(timezone=True), nullable=False),
        sa.Column("iniciada_em", sa.DateTime(timezone=True), nullable=True),
        sa.Column("terminada_em", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "situacao",
            _enum("situacao_execucao", "pendente", "em_andamento", "concluida", "falha"),
            nullable=False,
        ),
        sa.Column("cursos_lidos", sa.Integer(), nullable=False),
        sa.Column("versoes_novas", sa.Integer(), nullable=False),
        sa.Column("falhas", sa.Integer(), nullable=False),
        sa.Column("mensagem", sa.String(length=300), nullable=True),
        sa.ForeignKeyConstraint(
            ["unidade_id"],
            ["unidade.id"],
            name=op.f("fk_execucao_unidade_id_unidade"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["pedida_por_id"],
            ["usuario.id"],
            name=op.f("fk_execucao_pedida_por_id_usuario"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_execucao")),
    )
    op.create_index(op.f("ix_execucao_situacao"), "execucao", ["situacao"], unique=False)
    op.execute(
        "CREATE UNIQUE INDEX uq_execucao_pendente ON execucao (coalesce(unidade_id, 0)) "
        "WHERE situacao = 'pendente'"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS uq_execucao_pendente")
    op.drop_index(op.f("ix_execucao_situacao"), table_name="execucao")
    op.drop_table("execucao")
