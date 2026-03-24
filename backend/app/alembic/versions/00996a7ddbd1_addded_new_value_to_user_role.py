"""addded new value to user role

Revision ID: 00996a7ddbd1
Revises: 3ed08aee180f
Create Date: 2026-03-03 16:29:54.462139

"""
from alembic import op
import sqlalchemy as sa
import sqlmodel.sql.sqltypes


# revision identifiers, used by Alembic.
revision = '00996a7ddbd1'
down_revision = '3ed08aee180f'
branch_labels = None
depends_on = None


def upgrade():
    # 1. DEFINE the Enum objects first so they can be used in Columns
    # project_type_enum = sa.Enum('INTERNAL', 'EXTERNAL', name='project_type')
    # currency_type_enum = sa.Enum('NGN', 'USD', name='currency_type')
    user_role_enum = sa.Enum('APPADMIN', 'SUPERUSER', 'PMC', 'ADMIN', 'MANAGER', 'ENGINEER', 'PROJECT_DIRECTOR', name='user_role')

    # 2. Sync the Database Types
    # project_type_enum.create(op.get_bind(), checkfirst=True)
    # currency_type_enum.create(op.get_bind(), checkfirst=True)
    user_role_enum.create(op.get_bind(), checkfirst=True)

    # 3. Create tables using the defined objects
    # op.create_table('organization',
    #     sa.Column('name', sqlmodel.sql.sqltypes.AutoString(length=255), nullable=False),
    #     sa.Column('id', sa.Uuid(), nullable=False),
    #     sa.Column('is_deleted', sa.Boolean(), nullable=False),
    #     sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    #     sa.Column('updated_at', sa.DateTime(timezone=True), nullable=True),
    #     sa.PrimaryKeyConstraint('id')
    # )

    # op.create_table('project',
    #     sa.Column('name', sqlmodel.sql.sqltypes.AutoString(length=255), nullable=False),
    #     sa.Column('code', sqlmodel.sql.sqltypes.AutoString(length=255), nullable=False),
    #     sa.Column('id', sa.Uuid(), nullable=False),
    #     sa.Column('project_type', project_type_enum, nullable=False), # Now this is a valid type!
    #     sa.Column('currency', currency_type_enum, nullable=False),
    #     sa.Column('project_value', sa.Numeric(precision=10, scale=3), nullable=False),
    #     sa.PrimaryKeyConstraint('id')
    # )

    # 4. Update existing user table
    # op.add_column('user', sa.Column('role', user_role_enum, nullable=False, server_default='ENGINEER'))
    # op.alter_column("user", "role", server_default=None)


def downgrade():
    # 1. Drop columns and tables first

    # 2. Manually drop the ENUM types (PostgreSQL only)
    sa.Enum(name='user_role').drop(op.get_bind(), checkfirst=True)
 