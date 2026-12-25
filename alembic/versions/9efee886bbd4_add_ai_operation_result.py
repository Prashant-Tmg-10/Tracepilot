"""Add AI operation result

Revision ID: 9efee886bbd4
Revises: 760c0421bad3
Create Date: 2026-12-25 18:31:12.078634

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = '9efee886bbd4'
down_revision: Union[str, Sequence[str], None] = '760c0421bad3'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "ai_operations",
        sa.Column("result", postgresql.JSONB(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("ai_operations", "result")