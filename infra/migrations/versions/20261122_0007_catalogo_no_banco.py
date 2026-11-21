"""catálogo no banco

O banco passa a ser a fonte das unidades e dos cursos (cadastro pela tela); o seed YAML só faz a
carga inicial (`fatecorg-crawler semear`). `curso.ativo` tira um curso da coleta sem apagar o
histórico, e `curso_sugerido` guarda os cursos que o menu do site lista e que não estão
cadastrados.

Revision ID: 0007
Revises: 0006
Create Date: 2026-11-22 14:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "curso", sa.Column("ativo", sa.Boolean(), server_default=sa.true(), nullable=False)
    )
    op.create_table(
        "curso_sugerido",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("unidade_id", sa.Integer(), nullable=False),
        sa.Column("nome", sa.String(length=200), nullable=False),
        sa.Column("url", sa.String(length=500), nullable=False),
        sa.Column("visto_em", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ignorado", sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(
            ["unidade_id"],
            ["unidade.id"],
            name=op.f("fk_curso_sugerido_unidade_id_unidade"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_curso_sugerido")),
        sa.UniqueConstraint("unidade_id", "url", name=op.f("uq_curso_sugerido_unidade_id_url")),
    )


def downgrade() -> None:
    op.drop_table("curso_sugerido")
    op.drop_column("curso", "ativo")
