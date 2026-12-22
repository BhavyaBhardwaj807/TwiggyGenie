"""Make purchased line items append-only."""

from alembic import op

revision = "b02_snapshots"
down_revision = "dda9513ed9d1"


def upgrade():
    if op.get_bind().dialect.name == "postgresql":
        op.execute("""
            CREATE FUNCTION forbid_item_change() RETURNS trigger
            LANGUAGE plpgsql AS $$
            BEGIN
                RAISE EXCEPTION 'Order snapshots are immutable';
            END;
            $$
        """)
        op.execute("""
            CREATE TRIGGER immutable_items BEFORE UPDATE OR DELETE ON order_items
            FOR EACH ROW EXECUTE FUNCTION forbid_item_change()
        """)
    else:
        for verb in ("UPDATE", "DELETE"):
            op.execute(f"""
                CREATE TRIGGER immutable_{verb} BEFORE {verb} ON order_items
                BEGIN SELECT RAISE(ABORT, 'Order snapshots are immutable'); END
            """)


def downgrade():
    if op.get_bind().dialect.name == "postgresql":
        op.execute("DROP TRIGGER immutable_items ON order_items")
        op.execute("DROP FUNCTION forbid_item_change()")
    else:
        for verb in ("UPDATE", "DELETE"):
            op.execute(f"DROP TRIGGER immutable_{verb}")
