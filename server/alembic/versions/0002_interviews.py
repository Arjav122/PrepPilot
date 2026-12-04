"""interviews: saved agent state, topic and hint per turn, busy marker

Revision: 0002
Previous: 0001
"""

import sqlalchemy as sa
from alembic import op
from langgraph.checkpoint.postgres import PostgresSaver

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("interview_sessions", sa.Column("busy_until", sa.DateTime(timezone=True)))
    op.add_column("turns", sa.Column("hint", sa.Text()))
    op.add_column("turns", sa.Column("topic", sa.String(60), nullable=False))

    # LangGraph creates its own tables. It builds indexes in a way that cannot run in a transaction.
    # When an update of the library needs more, a test fails and asks for a new migration like this.
    with op.get_context().autocommit_block():
        PostgresSaver(op.get_bind().connection.driver_connection).setup()

    # These tables know only a text id, so a foreign key cannot clean them up.
    op.execute("""
        CREATE FUNCTION delete_checkpoints() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            DELETE FROM checkpoints WHERE thread_id = OLD.id::text;
            DELETE FROM checkpoint_blobs WHERE thread_id = OLD.id::text;
            DELETE FROM checkpoint_writes WHERE thread_id = OLD.id::text;
            RETURN OLD;
        END $$
    """)
    op.execute("""
        CREATE TRIGGER delete_checkpoints AFTER DELETE ON interview_sessions
        FOR EACH ROW EXECUTE FUNCTION delete_checkpoints()
    """)


def downgrade() -> None:
    op.execute("DROP TRIGGER delete_checkpoints ON interview_sessions")
    op.execute("DROP FUNCTION delete_checkpoints")
    for table in ("checkpoint_writes", "checkpoint_blobs", "checkpoints", "checkpoint_migrations"):
        op.drop_table(table)
    op.drop_column("turns", "topic")
    op.drop_column("turns", "hint")
    op.drop_column("interview_sessions", "busy_until")
