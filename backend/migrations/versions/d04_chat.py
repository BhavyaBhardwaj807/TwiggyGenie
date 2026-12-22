import sqlalchemy as sa
from alembic import op

revision = "d04_chat"
down_revision = "c03_constraints"


def upgrade():
    op.create_table(
        "conversations",
        sa.Column("id", sa.String, primary_key=True),
        sa.Column("user_id", sa.String, sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created", sa.Float, nullable=False),
        sa.Column("updated", sa.Float, nullable=False),
        sa.Column("state", sa.JSON, nullable=False),
        sa.Column("vault", sa.String),
        sa.Column("lease", sa.String),
        sa.Column("until", sa.Float, nullable=False),
    )
    op.create_index("ix_conversations_user_id", "conversations", ["user_id"])


def downgrade():
    op.drop_table("conversations")
