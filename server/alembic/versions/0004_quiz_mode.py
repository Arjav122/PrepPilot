"""quizzes: mode and end of an attempt

Revision: 0004
Previous: 0003
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Nothing could write to this table before, so it is empty and needs no default values.
    op.add_column("quiz_attempts", sa.Column("mode", sa.String(10), nullable=False))
    op.add_column("quiz_attempts", sa.Column("finished_at", sa.DateTime(timezone=True)))
    op.alter_column("quiz_attempts", "answers", existing_type=postgresql.JSONB(), nullable=False)
    op.create_check_constraint("mode", "quiz_attempts", "mode IN ('practice', 'timed')")


def downgrade() -> None:
    op.drop_constraint("mode", "quiz_attempts")
    op.alter_column("quiz_attempts", "answers", existing_type=postgresql.JSONB(), nullable=True)
    op.drop_column("quiz_attempts", "finished_at")
    op.drop_column("quiz_attempts", "mode")
