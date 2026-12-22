"""Persist additive cart restrictions across interfaces."""

import sqlalchemy as sa
from alembic import op

revision = "c03_constraints"
down_revision = "b02_snapshots"


def upgrade():
    op.add_column("carts", sa.Column("constraints", sa.JSON()))


def downgrade():
    op.drop_column("carts", "constraints")
