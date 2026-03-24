"""Create organization and sector models

Revision ID: d5c9e05cebd5
Revises: 67578e837412
Create Date: 2026-02-08 10:28:03.110509

"""
from alembic import op
import sqlalchemy as sa
import sqlmodel.sql.sqltypes


# revision identifiers, used by Alembic.
revision = 'd5c9e05cebd5'
down_revision = '67578e837412'
branch_labels = None
depends_on = None

def upgrade():
    # 1. DEFINE the Enum objects first so they can be used in Columns
    project_type_enum = sa.Enum('INTERNAL', 'EXTERNAL', name='project_type')
    currency_type_enum = sa.Enum('NGN', 'USD', name='currency_type')
    user_role_enum = sa.Enum('APPADMIN', 'SUPERUSER', 'PMC', 'ADMIN', 'MANAGER', 'ENGINEER', name='user_role')

    # 2. Sync the Database Types
    # project_type_enum.create(op.get_bind(), checkfirst=True)
    # currency_type_enum.create(op.get_bind(), checkfirst=True)
    user_role_enum.create(op.get_bind(), checkfirst=True)

    # 3. Create tables using the defined objects
    op.create_table('organization',
        sa.Column('name', sqlmodel.sql.sqltypes.AutoString(length=255), nullable=False),
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('is_deleted', sa.Boolean(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint('id')
    )

    op.create_table('project',
        sa.Column('name', sqlmodel.sql.sqltypes.AutoString(length=255), nullable=False),
        sa.Column('code', sqlmodel.sql.sqltypes.AutoString(length=255), nullable=False),
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('project_type', project_type_enum, nullable=False), # Now this is a valid type!
        sa.Column('currency', currency_type_enum, nullable=False),
        sa.Column('project_value', sa.Numeric(precision=10, scale=3), nullable=False),
        sa.PrimaryKeyConstraint('id')
    )

    # 4. Update existing user table
    op.add_column('user', sa.Column('role', user_role_enum, nullable=False, server_default='ENGINEER'))
    op.alter_column("user", "role", server_default=None)


def downgrade():
    # 1. Drop columns and tables first
    op.drop_column('user', 'role')
    op.drop_index(op.f('ix_sector_name'), table_name='sector')
    op.drop_table('sector')
    op.drop_index(op.f('ix_project_name'), table_name='project')
    op.drop_index(op.f('ix_project_code'), table_name='project')
    op.drop_table('project')
    op.drop_index(op.f('ix_organization_name'), table_name='organization')
    op.drop_table('organization')

    # 2. Manually drop the ENUM types (PostgreSQL only)
    sa.Enum(name='user_role').drop(op.get_bind(), checkfirst=True)
    sa.Enum(name='currency_type').drop(op.get_bind(), checkfirst=True)
    sa.Enum(name='project_type').drop(op.get_bind(), checkfirst=True)
