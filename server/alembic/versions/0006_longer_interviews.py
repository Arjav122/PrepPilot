"""interviews: up to 30 questions

Revision: 0006
Previous: 0005
"""

from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None

NAME = "ck_interview_sessions_num_questions"


def upgrade() -> None:
    op.drop_constraint(op.f(NAME), "interview_sessions")
    op.create_check_constraint(op.f(NAME), "interview_sessions", "num_questions BETWEEN 1 AND 30")


def downgrade() -> None:
    op.drop_constraint(op.f(NAME), "interview_sessions")
    op.create_check_constraint(op.f(NAME), "interview_sessions", "num_questions BETWEEN 1 AND 20")
