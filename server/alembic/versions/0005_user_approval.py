"""users: approval by an admin before the AI can be used

Revision: 0005
Previous: 0004
"""

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("is_approved", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    # Accounts made before the approval step keep working. Demo accounts never use the AI.
    op.execute("UPDATE users SET is_approved = true WHERE email NOT LIKE '%@demo.invalid'")


def downgrade() -> None:
    op.drop_column("users", "is_approved")
