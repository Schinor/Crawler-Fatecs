"""tokens anteriores à troca de senha

`usuario.sessoes_desde`: tokens de acesso emitidos antes deste momento deixam de valer. É gravado
quando a senha muda (pela pessoa, pelo admin ou pelo terminal), para que um token roubado não
sobreviva à troca (achado B-3 da rodada 2 do pentest).

Revision ID: 0008
Revises: 0007
Create Date: 2026-11-27 10:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0008"
down_revision: str | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("usuario", sa.Column("sessoes_desde", sa.DateTime(timezone=True)))


def downgrade() -> None:
    op.drop_column("usuario", "sessoes_desde")
