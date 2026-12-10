"""migrate legacy group task assignments

Revision ID: 764fde0e2e67
Revises: 07de4a85d9bb
Create Date: 2026-12-10 20:32:39.740853

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '764fde0e2e67'
down_revision: Union[str, Sequence[str], None] = '07de4a85d9bb'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    connection = op.get_bind()

    connection.execute(
        sa.text("""
            INSERT INTO group_task_assignment
                (task_id, user_id, completed)
            SELECT
                id,
                assigned_to,
                completed
            FROM group_tasks
            WHERE assigned_to IS NOT NULL
            ON CONFLICT (task_id, user_id) DO NOTHING
        """)
    )

def downgrade() -> None:
    """Downgrade schema."""
    pass
