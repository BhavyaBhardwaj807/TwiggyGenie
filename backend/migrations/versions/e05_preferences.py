"""Account-owned soft preferences and suppression records."""

import sqlalchemy as sa
from alembic import op

revision = "e05_preferences"
down_revision = "d04_chat"


def upgrade():
    op.create_table(
        "preferences",
        sa.Column("id", sa.String, primary_key=True),
        sa.Column("created", sa.Float, nullable=False),
        sa.Column("updated", sa.Float, nullable=False),
        sa.Column("user_id", sa.String, sa.ForeignKey("users.id"), nullable=False),
        sa.Column("kind", sa.String, nullable=False),
        sa.Column("slot", sa.String, nullable=False),
        sa.Column("value", sa.JSON, nullable=False),
        sa.Column("source", sa.String, nullable=False),
        sa.Column("confidence", sa.Float, nullable=False),
        sa.Column("suppressed", sa.Boolean, nullable=False),
        sa.CheckConstraint("confidence between 0 and 1"),
        sa.CheckConstraint("source in ('explicit','inferred')"),
        sa.UniqueConstraint("user_id", "kind", "slot"),
    )
    op.create_index("ix_preferences_user_id", "preferences", ["user_id"])
    op.create_index("ix_orders_recent", "orders", ["user_id", "status", "created"])


def downgrade():
    op.drop_index("ix_orders_recent", table_name="orders")
    op.drop_table("preferences")
