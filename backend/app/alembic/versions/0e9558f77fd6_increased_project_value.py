"""increased project value

Revision ID: 0e9558f77fd6
Revises: d645bc2f56e9
Create Date: 2026-03-03 11:54:37.869934

"""
from alembic import op
import sqlalchemy as sa
import sqlmodel.sql.sqltypes


# revision identifiers, used by Alembic.
revision = '0e9558f77fd6'
down_revision = 'd645bc2f56e9'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Adjust 'project' to your actual table name
    # Using 'Numeric' without arguments removes the precision/scale limits
    op.alter_column('project', 'project_value',
               existing_type=sa.NUMERIC(),
               type_=sa.Numeric(),
               existing_nullable=False)

def downgrade() -> None:
    op.alter_column('project', 'project_value',
               existing_type=sa.Numeric(),
               type_=sa.NUMERIC(),
               existing_nullable=False)
