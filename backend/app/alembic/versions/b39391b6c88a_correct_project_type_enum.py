"""correct project type enum

Revision ID: b39391b6c88a
Revises: 1950ea533eb1
Create Date: 2026-02-11 14:40:52.351805

"""
from alembic import op
import sqlalchemy as sa
import sqlmodel.sql.sqltypes


# revision identifiers, used by Alembic.
revision = 'b39391b6c88a'
down_revision = '1950ea533eb1'
branch_labels = None
depends_on = None


def upgrade():
    # 1. Create the new Enum type (Lowercase values)
    project_type_enum = sa.Enum(
        'oil_gas_drilling',
        'oil_gas_pipeline',
        'civil_construction',
        'chemical',
        'food',
        'water',
        'aviation',
        'defence',
        name='project_type'
    )
    
    # Since 'project_type' already exists (as internal/external), 
    # we need to handle the replacement.
    # Note: If you are on Postgres, we drop the old type after moving the column.
    
    # 2. Temporary change column to text to break the link to the old Enum
    op.execute('ALTER TABLE project ALTER COLUMN project_type TYPE TEXT USING project_type::text')
    
    # 3. Drop the old Enum type
    op.execute('DROP TYPE project_type')
    
    # 4. Create the new Enum type
    project_type_enum.create(op.get_bind())

    # 5. Convert column back to the new Enum type
    # WARNING: Existing 'internal'/'external' data will cause an error 
    # unless you map them to one of the new values or allow NULLs.
    op.execute(
        "ALTER TABLE project ALTER COLUMN project_type TYPE project_type "
        "USING (CASE "
        "WHEN project_type = 'internal' THEN 'civil_construction'::project_type " # Mapping example
        "ELSE 'civil_construction'::project_type END)"
    )


def downgrade():
    # 1. Revert column to text
    op.execute('ALTER TABLE project ALTER COLUMN project_type TYPE TEXT USING project_type::text')
    
    # 2. Drop the new Enum
    op.execute('DROP TYPE project_type')
    
    # 3. Re-create the old Enum (internal, external)
    old_enum = sa.Enum('internal', 'external', name='project_type')
    old_enum.create(op.get_bind())
    
    # 4. Convert column back to old Enum
    op.execute(
        "ALTER TABLE project ALTER COLUMN project_type TYPE project_type "
        "USING (CASE "
        "WHEN project_type = 'civil_construction' THEN 'internal'::project_type "
        "ELSE 'internal'::project_type END)"
    )