"""cocina, equipo y carta: roles.kitchen_only y menu_schedules

Primera migración que CONSERVA los datos (la 0002 fue la última que borraba): añade la tabla de horarios de las
categorías y la columna que marca un rol como «solo cocina», y activa esa marca en el rol de sistema Cocinero.

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-08
"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '0003'
down_revision = '0002'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('menu_schedules',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('category_id', sa.Integer(), nullable=False),
    sa.Column('days', sa.Integer(), server_default=sa.text('127'), nullable=False),
    sa.Column('starts_at', sa.Time(), nullable=True),
    sa.Column('ends_at', sa.Time(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
    sa.CheckConstraint('days BETWEEN 1 AND 127', name=op.f('ck_menu_schedules_days_valid')),
    sa.CheckConstraint('starts_at IS NULL OR ends_at IS NULL OR starts_at < ends_at', name=op.f('ck_menu_schedules_window_valid')),
    sa.ForeignKeyConstraint(['category_id'], ['categories.id'], name=op.f('fk_menu_schedules_category_id_categories')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_menu_schedules'))
    )
    op.create_index(op.f('ix_menu_schedules_category_id'), 'menu_schedules', ['category_id'], unique=False)
    op.add_column('roles', sa.Column('kitchen_only', sa.Boolean(), server_default=sa.false(), nullable=False))

    # El cocinero (rol de sistema) solo ve los platos que pasan por cocina
    roles = sa.table('roles', sa.column('code', sa.String), sa.column('restaurant_id', sa.Integer), sa.column('kitchen_only', sa.Boolean))
    op.execute(roles.update().where(sa.and_(roles.c.code == 'cook', roles.c.restaurant_id.is_(None))).values(kitchen_only=True))


def downgrade():
    if op.get_bind().dialect.name == "sqlite":
        # Alembic quitaría la columna recreando la tabla, y al borrar la antigua SQLite (con las claves foráneas
        # activas) borraría en cascada los privilegios de cada rol. El DROP COLUMN nativo (SQLite 3.35 o posterior) no.
        op.execute(sa.text("ALTER TABLE roles DROP COLUMN kitchen_only"))
    else:
        op.drop_column('roles', 'kitchen_only')
    op.drop_index(op.f('ix_menu_schedules_category_id'), table_name='menu_schedules')
    op.drop_table('menu_schedules')
