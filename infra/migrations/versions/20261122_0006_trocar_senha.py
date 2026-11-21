"""senha temporária

`usuario.trocar_senha`: a conta criada (ou com a senha redefinida) pelo admin na tela recebe uma
senha temporária e precisa trocá-la no primeiro acesso.

Revision ID: 0006
Revises: 0005
Create Date: 2026-11-22 10:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "usuario",
        sa.Column("trocar_senha", sa.Boolean(), server_default=sa.false(), nullable=False),
    )


def downgrade() -> None:
    op.drop_column("usuario", "trocar_senha")
