"""Optional account display name."""

import sqlalchemy as sa
from alembic import op

revision = "f06_name"
down_revision = "e05_preferences"


def upgrade():
    op.add_column("users", sa.Column("name", sa.String(80)))


def downgrade():
    op.drop_column("users", "name")
