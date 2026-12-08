"""reinicio: esquema v3 (roles, invitaciones, archivado, estado por plato y cobro plato a plato)

Fase de pruebas: no se migran datos. Esta migración BORRA las tablas de la app (las de las versiones anteriores y sus
dependientes por clave foránea), crea el esquema v3 desde cero e inserta los datos de partida: los privilegios y los
cuatro roles de sistema (propietario, encargado, camarero y cocinero). Cualquier otra tabla de la base de datos se deja
como está. Es la última migración que borra datos: las siguientes conservarán lo que haya.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-07
"""
import importlib.util
import pathlib

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision = '0002'
down_revision = '0001'
branch_labels = None
depends_on = None

# Tablas que son de esta app (versiones 1, 2 y 3). Se borran si existen, junto con las que dependen de ellas.
APP_TABLES = {
    "users", "customers", "restaurants", "tables", "menu_items", "reservations", "facilities",  # versión 1
    "users_restaurants", "items", "payment_methods", "orders", "orders_item", "bills",  # versión 2
    "roles", "privileges", "privilege_role", "users_restaurants_roles", "invitations",  # versión 3
    "categories", "item_categories", "bill_items",
}

# --- Datos de partida --------------------------------------------------------------------------------------------
# (código que comprueba el programa, texto para mostrar, categoría)
PRIVILEGES = [
    ("orders.view", "Ver comandas", "Pedidos"),
    ("orders.create", "Crear comandas", "Pedidos"),
    ("orders.edit_own", "Editar las comandas que tomó", "Pedidos"),
    ("orders.edit_any", "Editar cualquier comanda", "Pedidos"),
    ("orders.cancel", "Cancelar platos o comandas", "Pedidos"),
    ("orders.set_status", "Cambiar el estado de un plato", "Pedidos"),
    ("bills.issue", "Emitir facturas", "Facturación"),
    ("bills.pay", "Cobrar facturas", "Facturación"),
    ("bills.void", "Anular facturas pendientes", "Facturación"),
    ("bills.view_history", "Ver el historial de facturas", "Facturación"),
    ("payments.manage", "Crear métodos de pago", "Facturación"),
    ("menu.manage", "Gestionar platos y categorías", "Menú"),
    ("tables.manage", "Gestionar mesas y zonas", "Mesas"),
    ("reservations.manage", "Ver y cancelar reservas", "Reservas"),
    ("team.manage", "Invitar, otorgar y quitar roles", "Equipo"),
    ("restaurant.manage", "Editar o eliminar el restaurante", "Restaurante"),
]

# (código, nombre, descripción, tiene todos los privilegios). El propietario no necesita filas en privilege_role.
ROLES = [
    ("owner", "Propietario", "Tiene todos los privilegios, también los que se creen en el futuro.", True),
    ("manager", "Encargado", "Gestiona el menú, las mesas, la facturación y el equipo; no puede dar el rol de propietario.", False),
    ("waiter", "Camarero", "Toma comandas, edita las suyas, emite y cobra facturas.", False),
    ("cook", "Cocinero", "Ve los platos de cocina y cambia su estado.", False),
]

ROLE_PRIVILEGES = {
    "manager": [code for code, _name, _category in PRIVILEGES if code != "restaurant.manage"],
    "waiter": ["orders.view", "orders.create", "orders.edit_own", "orders.set_status", "bills.issue", "bills.pay"],
    "cook": ["orders.view", "orders.set_status", "bills.issue"],
}


def drop_legacy_schema():
    """Borra las tablas de la app que existan y las que dependen de ellas (no toca ninguna otra)."""
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing = set(inspector.get_table_names())
    doomed = existing & APP_TABLES
    if not doomed:
        return

    # También las tablas que dependen de las anteriores por clave foránea, de forma transitiva.
    grew = True
    while grew:
        grew = False
        for name in sorted(existing - doomed):
            if any(fk["referred_table"] in doomed for fk in inspector.get_foreign_keys(name)):
                doomed.add(name)
                grew = True

    if bind.dialect.name == "postgresql":
        quote = bind.dialect.identifier_preparer.quote
        for name in sorted(doomed):
            op.execute(f"DROP TABLE IF EXISTS {quote(name)} CASCADE")
        return

    # SQLite y otras: no hay CASCADE, así que primero se borran las tablas que dependen de otras.
    remaining = set(doomed)
    while remaining:
        free = [
            name for name in sorted(remaining)
            if not any(fk["referred_table"] == name for other in remaining - {name} for fk in inspector.get_foreign_keys(other))
        ]
        for name in free or sorted(remaining):  # si hubiera un ciclo, se intenta igualmente
            op.drop_table(name)
            remaining.discard(name)


def seed_roles_and_privileges():
    bind = op.get_bind()
    privileges = sa.table(
        "privileges", sa.column("id", sa.Integer), sa.column("code", sa.String), sa.column("name", sa.String),
        sa.column("category", sa.String),
    )
    roles = sa.table(
        "roles", sa.column("id", sa.Integer), sa.column("code", sa.String), sa.column("name", sa.String),
        sa.column("description", sa.String), sa.column("all_privileges", sa.Boolean),
    )
    links = sa.table("privilege_role", sa.column("privilege_id", sa.Integer), sa.column("role_id", sa.Integer))

    op.bulk_insert(privileges, [{"code": code, "name": name, "category": category} for code, name, category in PRIVILEGES])
    op.bulk_insert(roles, [
        {"code": code, "name": name, "description": description, "all_privileges": everything}
        for code, name, description, everything in ROLES
    ])
    # Sin ids fijos: así la secuencia de PostgreSQL sigue en orden.
    privilege_ids = {code: pid for pid, code in bind.execute(sa.select(privileges.c.id, privileges.c.code))}
    role_ids = {code: rid for rid, code in bind.execute(sa.select(roles.c.id, roles.c.code))}
    op.bulk_insert(links, [
        {"privilege_id": privilege_ids[privilege], "role_id": role_ids[role]}
        for role, codes in ROLE_PRIVILEGES.items()
        for privilege in codes
    ])


def upgrade():
    drop_legacy_schema()
    op.create_table('privileges',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('code', sa.String(length=50), nullable=False),
    sa.Column('name', sa.String(length=80), nullable=False),
    sa.Column('description', sa.String(length=200), nullable=True),
    sa.Column('category', sa.String(length=30), nullable=True),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_privileges')),
    sa.UniqueConstraint('code', name=op.f('uq_privileges_code'))
    )
    op.create_table('restaurants',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('name', sa.String(length=120), nullable=False),
    sa.Column('phone', sa.String(length=30), nullable=True),
    sa.Column('address', sa.String(length=200), nullable=True),
    sa.Column('longitude', sa.Float(), nullable=True),
    sa.Column('latitude', sa.Float(), nullable=True),
    sa.Column('logotipo_url', sa.String(length=500), nullable=True),
    sa.Column('timezone', sa.String(length=64), server_default='Europe/Madrid', nullable=False),
    sa.Column('jsonb_data', sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), 'postgresql'), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
    sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_restaurants'))
    )
    op.create_table('users',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('username', sa.String(length=80), nullable=False),
    sa.Column('email', sa.String(length=254), nullable=True),
    sa.Column('hashed_password', sa.String(length=255), nullable=True),
    sa.Column('is_active', sa.Boolean(), server_default=sa.true(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
    sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_users')),
    sa.UniqueConstraint('email', name=op.f('uq_users_email'))
    )
    op.create_table('categories',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('restaurant_id', sa.Integer(), nullable=False),
    sa.Column('name', sa.String(length=80), nullable=False),
    sa.Column('position', sa.Integer(), server_default=sa.text('0'), nullable=False),
    sa.Column('active', sa.Boolean(), server_default=sa.true(), nullable=False),
    sa.Column('visible_menu', sa.Boolean(), server_default=sa.true(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
    sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
    sa.ForeignKeyConstraint(['restaurant_id'], ['restaurants.id'], name=op.f('fk_categories_restaurant_id_restaurants')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_categories'))
    )
    op.create_index(op.f('ix_categories_restaurant_id'), 'categories', ['restaurant_id'], unique=False)
    op.create_index('uq_categories_restaurant_name', 'categories', ['restaurant_id', 'name'], unique=True, postgresql_where=sa.text('deleted_at IS NULL'), sqlite_where=sa.text('deleted_at IS NULL'))
    op.create_table('customers',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=True),
    sa.Column('name', sa.String(length=80), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
    sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_customers_user_id_users'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_customers'))
    )
    op.create_index(op.f('ix_customers_user_id'), 'customers', ['user_id'], unique=False)
    op.create_index('uq_customers_user_active', 'customers', ['user_id'], unique=True, postgresql_where=sa.text('deleted_at IS NULL'), sqlite_where=sa.text('deleted_at IS NULL'))
    op.create_table('facilities',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('restaurant_id', sa.Integer(), nullable=False),
    sa.Column('name', sa.String(length=80), nullable=False),
    sa.Column('location_type', sa.String(length=40), nullable=True),
    sa.Column('description', sa.String(length=200), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
    sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
    sa.ForeignKeyConstraint(['restaurant_id'], ['restaurants.id'], name=op.f('fk_facilities_restaurant_id_restaurants')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_facilities'))
    )
    op.create_index(op.f('ix_facilities_restaurant_id'), 'facilities', ['restaurant_id'], unique=False)
    op.create_table('items',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('restaurant_id', sa.Integer(), nullable=False),
    sa.Column('name', sa.String(length=120), nullable=False),
    sa.Column('description', sa.String(length=300), nullable=True),
    sa.Column('price', sa.Numeric(precision=10, scale=2, asdecimal=False), nullable=False),
    sa.Column('necesita_cocina', sa.Boolean(), server_default=sa.true(), nullable=False),
    sa.Column('imagen_url', sa.String(length=500), nullable=True),
    sa.Column('active', sa.Boolean(), server_default=sa.true(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
    sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
    sa.ForeignKeyConstraint(['restaurant_id'], ['restaurants.id'], name=op.f('fk_items_restaurant_id_restaurants')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_items'))
    )
    op.create_index(op.f('ix_items_restaurant_id'), 'items', ['restaurant_id'], unique=False)
    op.create_index('uq_items_restaurant_name', 'items', ['restaurant_id', 'name'], unique=True, postgresql_where=sa.text('deleted_at IS NULL'), sqlite_where=sa.text('deleted_at IS NULL'))
    op.create_table('payment_methods',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('restaurant_id', sa.Integer(), nullable=False),
    sa.Column('name', sa.String(length=60), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
    sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
    sa.ForeignKeyConstraint(['restaurant_id'], ['restaurants.id'], name=op.f('fk_payment_methods_restaurant_id_restaurants')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_payment_methods'))
    )
    op.create_index(op.f('ix_payment_methods_restaurant_id'), 'payment_methods', ['restaurant_id'], unique=False)
    op.create_index('uq_payment_methods_name', 'payment_methods', ['restaurant_id', 'name'], unique=True, postgresql_where=sa.text('deleted_at IS NULL'), sqlite_where=sa.text('deleted_at IS NULL'))
    op.create_table('roles',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('restaurant_id', sa.Integer(), nullable=True),
    sa.Column('code', sa.String(length=30), nullable=True),
    sa.Column('name', sa.String(length=60), nullable=False),
    sa.Column('description', sa.String(length=200), nullable=True),
    sa.Column('all_privileges', sa.Boolean(), server_default=sa.false(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
    sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
    sa.ForeignKeyConstraint(['restaurant_id'], ['restaurants.id'], name=op.f('fk_roles_restaurant_id_restaurants')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_roles')),
    sa.UniqueConstraint('code', name=op.f('uq_roles_code'))
    )
    op.create_index(op.f('ix_roles_restaurant_id'), 'roles', ['restaurant_id'], unique=False)
    op.create_index('uq_roles_restaurant_name', 'roles', ['restaurant_id', 'name'], unique=True, postgresql_where=sa.text('deleted_at IS NULL'), sqlite_where=sa.text('deleted_at IS NULL'))
    op.create_table('invitations',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('restaurant_id', sa.Integer(), nullable=False),
    sa.Column('role_id', sa.Integer(), nullable=False),
    sa.Column('email', sa.String(length=254), nullable=False),
    sa.Column('invited_by_user_id', sa.Integer(), nullable=True),
    sa.Column('token_hash', sa.String(length=64), nullable=False),
    sa.Column('status', sa.String(length=12), server_default='pendiente', nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
    sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('responded_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('accepted_by_user_id', sa.Integer(), nullable=True),
    sa.ForeignKeyConstraint(['accepted_by_user_id'], ['users.id'], name=op.f('fk_invitations_accepted_by_user_id_users'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['invited_by_user_id'], ['users.id'], name=op.f('fk_invitations_invited_by_user_id_users'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['restaurant_id'], ['restaurants.id'], name=op.f('fk_invitations_restaurant_id_restaurants')),
    sa.ForeignKeyConstraint(['role_id'], ['roles.id'], name=op.f('fk_invitations_role_id_roles')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_invitations')),
    sa.UniqueConstraint('token_hash', name=op.f('uq_invitations_token_hash'))
    )
    op.create_index(op.f('ix_invitations_restaurant_id'), 'invitations', ['restaurant_id'], unique=False)
    op.create_index('uq_invitations_pending', 'invitations', ['restaurant_id', 'email'], unique=True, postgresql_where=sa.text("status = 'pendiente'"), sqlite_where=sa.text("status = 'pendiente'"))
    op.create_table('item_categories',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('category_id', sa.Integer(), nullable=False),
    sa.Column('item_id', sa.Integer(), nullable=False),
    sa.Column('position', sa.Integer(), server_default=sa.text('0'), nullable=False),
    sa.Column('visible_menu', sa.Boolean(), server_default=sa.true(), nullable=False),
    sa.ForeignKeyConstraint(['category_id'], ['categories.id'], name=op.f('fk_item_categories_category_id_categories'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['item_id'], ['items.id'], name=op.f('fk_item_categories_item_id_items'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_item_categories')),
    sa.UniqueConstraint('category_id', 'item_id', name='uq_item_categories_pair')
    )
    op.create_table('privilege_role',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('privilege_id', sa.Integer(), nullable=False),
    sa.Column('role_id', sa.Integer(), nullable=False),
    sa.ForeignKeyConstraint(['privilege_id'], ['privileges.id'], name=op.f('fk_privilege_role_privilege_id_privileges'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['role_id'], ['roles.id'], name=op.f('fk_privilege_role_role_id_roles'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_privilege_role')),
    sa.UniqueConstraint('privilege_id', 'role_id', name='uq_privilege_role_pair')
    )
    op.create_table('tables',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('restaurant_id', sa.Integer(), nullable=False),
    sa.Column('facility_id', sa.Integer(), nullable=True),
    sa.Column('name', sa.String(length=40), nullable=False),
    sa.Column('capacity', sa.Integer(), nullable=False),
    sa.Column('additional_details_jsonb', sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), 'postgresql'), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
    sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
    sa.ForeignKeyConstraint(['facility_id'], ['facilities.id'], name=op.f('fk_tables_facility_id_facilities'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['restaurant_id'], ['restaurants.id'], name=op.f('fk_tables_restaurant_id_restaurants')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_tables'))
    )
    op.create_index(op.f('ix_tables_restaurant_id'), 'tables', ['restaurant_id'], unique=False)
    op.create_table('users_restaurants_roles',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('restaurant_id', sa.Integer(), nullable=False),
    sa.Column('role_id', sa.Integer(), nullable=False),
    sa.Column('assigned_by_user_id', sa.Integer(), nullable=True),
    sa.Column('assigned_at', sa.DateTime(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
    sa.Column('ended_at', sa.DateTime(timezone=True), nullable=True),
    sa.ForeignKeyConstraint(['assigned_by_user_id'], ['users.id'], name=op.f('fk_users_restaurants_roles_assigned_by_user_id_users'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['restaurant_id'], ['restaurants.id'], name=op.f('fk_users_restaurants_roles_restaurant_id_restaurants')),
    sa.ForeignKeyConstraint(['role_id'], ['roles.id'], name=op.f('fk_users_restaurants_roles_role_id_roles')),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_users_restaurants_roles_user_id_users')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_users_restaurants_roles'))
    )
    op.create_index(op.f('ix_users_restaurants_roles_restaurant_id'), 'users_restaurants_roles', ['restaurant_id'], unique=False)
    op.create_index(op.f('ix_users_restaurants_roles_user_id'), 'users_restaurants_roles', ['user_id'], unique=False)
    op.create_index('uq_users_restaurants_roles_active', 'users_restaurants_roles', ['user_id', 'restaurant_id'], unique=True, postgresql_where=sa.text('ended_at IS NULL'), sqlite_where=sa.text('ended_at IS NULL'))
    op.create_table('bills',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('restaurant_id', sa.Integer(), nullable=False),
    sa.Column('table_id', sa.Integer(), nullable=True),
    sa.Column('table_name', sa.String(length=40), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=True),
    sa.Column('customer_id', sa.Integer(), nullable=True),
    sa.Column('payment_method_id', sa.Integer(), nullable=True),
    sa.Column('open_datetime', sa.DateTime(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
    sa.Column('close_datetime', sa.DateTime(timezone=True), nullable=True),
    sa.Column('voided_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('voided_by_user_id', sa.Integer(), nullable=True),
    sa.Column('total', sa.Numeric(precision=10, scale=2, asdecimal=False), nullable=False),
    sa.ForeignKeyConstraint(['customer_id'], ['customers.id'], name=op.f('fk_bills_customer_id_customers'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['payment_method_id'], ['payment_methods.id'], name=op.f('fk_bills_payment_method_id_payment_methods'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['restaurant_id'], ['restaurants.id'], name=op.f('fk_bills_restaurant_id_restaurants')),
    sa.ForeignKeyConstraint(['table_id'], ['tables.id'], name=op.f('fk_bills_table_id_tables'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_bills_user_id_users'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['voided_by_user_id'], ['users.id'], name=op.f('fk_bills_voided_by_user_id_users'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_bills'))
    )
    op.create_index(op.f('ix_bills_restaurant_id'), 'bills', ['restaurant_id'], unique=False)
    op.create_index(op.f('ix_bills_table_id'), 'bills', ['table_id'], unique=False)
    op.create_table('orders',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('restaurant_id', sa.Integer(), nullable=False),
    sa.Column('table_id', sa.Integer(), nullable=True),
    sa.Column('user_id', sa.Integer(), nullable=True),
    sa.Column('customer_id', sa.Integer(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
    sa.Column('requests', sa.String(length=300), nullable=True),
    sa.ForeignKeyConstraint(['customer_id'], ['customers.id'], name=op.f('fk_orders_customer_id_customers'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['restaurant_id'], ['restaurants.id'], name=op.f('fk_orders_restaurant_id_restaurants')),
    sa.ForeignKeyConstraint(['table_id'], ['tables.id'], name=op.f('fk_orders_table_id_tables'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_orders_user_id_users'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_orders'))
    )
    op.create_index(op.f('ix_orders_restaurant_id'), 'orders', ['restaurant_id'], unique=False)
    op.create_index(op.f('ix_orders_table_id'), 'orders', ['table_id'], unique=False)
    op.create_table('reservations',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('table_id', sa.Integer(), nullable=False),
    sa.Column('customer_id', sa.Integer(), nullable=False),
    sa.Column('date', sa.Date(), nullable=False),
    sa.Column('time', sa.Time(), nullable=False),
    sa.Column('status', sa.String(length=12), server_default='confirmada', nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
    sa.Column('cancelled_at', sa.DateTime(timezone=True), nullable=True),
    sa.ForeignKeyConstraint(['customer_id'], ['customers.id'], name=op.f('fk_reservations_customer_id_customers')),
    sa.ForeignKeyConstraint(['table_id'], ['tables.id'], name=op.f('fk_reservations_table_id_tables')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_reservations'))
    )
    op.create_index(op.f('ix_reservations_customer_id'), 'reservations', ['customer_id'], unique=False)
    op.create_index(op.f('ix_reservations_table_id'), 'reservations', ['table_id'], unique=False)
    op.create_index('uq_reservations_slot', 'reservations', ['table_id', 'date', 'time'], unique=True, postgresql_where=sa.text("status = 'confirmada'"), sqlite_where=sa.text("status = 'confirmada'"))
    op.create_table('orders_item',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('order_id', sa.Integer(), nullable=False),
    sa.Column('item_id', sa.Integer(), nullable=True),
    sa.Column('user_id', sa.Integer(), nullable=True),
    sa.Column('item_name', sa.String(length=120), nullable=False),
    sa.Column('unit_price', sa.Numeric(precision=10, scale=2, asdecimal=False), nullable=False),
    sa.Column('quantity', sa.Integer(), nullable=False),
    sa.Column('status', sa.String(length=20), server_default='pedido', nullable=False),
    sa.Column('status_updated_at', sa.DateTime(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
    sa.Column('notes', sa.String(length=300), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
    sa.ForeignKeyConstraint(['item_id'], ['items.id'], name=op.f('fk_orders_item_item_id_items'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['order_id'], ['orders.id'], name=op.f('fk_orders_item_order_id_orders')),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_orders_item_user_id_users'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_orders_item'))
    )
    op.create_index(op.f('ix_orders_item_item_id'), 'orders_item', ['item_id'], unique=False)
    op.create_index(op.f('ix_orders_item_order_id'), 'orders_item', ['order_id'], unique=False)
    op.create_table('bill_items',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('bill_id', sa.Integer(), nullable=False),
    sa.Column('order_item_id', sa.Integer(), nullable=True),
    sa.Column('item_name', sa.String(length=120), nullable=False),
    sa.Column('unit_price', sa.Numeric(precision=10, scale=2, asdecimal=False), nullable=False),
    sa.Column('quantity', sa.Integer(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
    sa.ForeignKeyConstraint(['bill_id'], ['bills.id'], name=op.f('fk_bill_items_bill_id_bills')),
    sa.ForeignKeyConstraint(['order_item_id'], ['orders_item.id'], name=op.f('fk_bill_items_order_item_id_orders_item'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_bill_items'))
    )
    op.create_index(op.f('ix_bill_items_bill_id'), 'bill_items', ['bill_id'], unique=False)
    op.create_index(op.f('ix_bill_items_order_item_id'), 'bill_items', ['order_item_id'], unique=False)

    seed_roles_and_privileges()


def downgrade():
    """Vuelve al esquema de la versión 2, vacío: borra el esquema v3 y ejecuta la migración 0001 para crear el suyo.
    Los datos no se recuperan."""
    drop_legacy_schema()  # borra todo lo de la app, también tablas sueltas como privileges
    path = pathlib.Path(__file__).with_name("0001_esquema_inicial.py")
    spec = importlib.util.spec_from_file_location("migration_0001", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.upgrade()
