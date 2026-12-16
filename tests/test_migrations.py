"""Pruebas de las migraciones: arranque sobre una base con restos de versiones anteriores (se descartan, sin tocar tablas
ajenas, incluida la «alembic_version» de otra app: el fallo de Render con la revisión '0003'), paso de la v2 a la v3 con
datos (reinicio), datos de partida (roles y privilegios), claves foráneas, índices únicos parciales, valores por
defecto, ausencia de cambios pendientes e ida y vuelta.

Desde la raíz del repositorio:
    python tests/test_migrations.py                    # con SQLite temporal
    TEST_DATABASE_URL=postgresql://usuario:clave@host/base_vacia python tests/test_migrations.py postgres
"""
import os
import sys
import tempfile

import sqlalchemy as sa

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from flask_migrate import check, downgrade, upgrade  # noqa: E402

from backend import MIGRATIONS_DIR, VERSION_TABLE, create_app  # noqa: E402
from backend.core.config import normalize_url  # noqa: E402
from backend.core.extensions import db  # noqa: E402

kind = sys.argv[1] if len(sys.argv) > 1 else "sqlite"
url = "sqlite:///" + os.path.join(tempfile.mkdtemp(), "test.db") if kind == "sqlite" else os.environ["TEST_DATABASE_URL"]
# Tablas ajenas a la app: ninguna migración debe tocarlas. «alembic_version» es la de otro juego de migraciones que usó
# la misma base de datos (en Render decía '0003'): esta app tiene la suya propia y no debe ni leerla ni cambiarla.
OTHERS = {"auditoria_externa", "alembic_version"}
V2 = {VERSION_TABLE, "bills", "customers", "items", "orders", "orders_item", "payment_methods", "reservations",
      "restaurants", "tables", "users", "users_restaurants"}
V3 = {VERSION_TABLE, "bill_items", "bills", "categories", "customers", "facilities", "invitations", "item_categories",
      "items", "menu_schedules", "orders", "orders_item", "payment_methods", "privilege_role", "privileges", "reservations",
      "restaurants", "roles", "tables", "users", "users_restaurants_roles"}
passed = 0


def ok(condition, label):
    global passed
    if not condition:
        print("  FALLO:", label)
        sys.exit(1)
    passed += 1


def scalar(sql, **params):
    with db.engine.connect() as conn:
        return conn.execute(sa.text(sql), params).scalar()


def fails(sql, **params):
    """True si la base de datos rechaza la sentencia (restricción única, not null...)."""
    try:
        with db.engine.begin() as conn:
            conn.execute(sa.text(sql), params)
        return False
    except sa.exc.IntegrityError:
        return True


def names(sql):
    with db.engine.connect() as conn:
        return [r[0] for r in conn.execute(sa.text(sql))]


# 1) Una base de datos con restos de la versión 1, otras tablas que dependen de ellas (como un antiguo order_items ->
#    menu_items) y una tabla que no es de esta app y que no se debe tocar.
engine = sa.create_engine(normalize_url(url))
with engine.begin() as conn:
    for ddl in (
        "CREATE TABLE users (id INTEGER PRIMARY KEY, name VARCHAR(80) NOT NULL)",
        "CREATE TABLE restaurants (id INTEGER PRIMARY KEY, user_id INTEGER REFERENCES users(id), name VARCHAR(120) NOT NULL)",
        "CREATE TABLE tables (id INTEGER PRIMARY KEY, restaurant_id INTEGER REFERENCES restaurants(id), name VARCHAR(40))",
        "CREATE TABLE menu_items (id INTEGER PRIMARY KEY, restaurant_id INTEGER REFERENCES restaurants(id), name VARCHAR(120))",
        "CREATE TABLE customers (id INTEGER PRIMARY KEY, name VARCHAR(80))",
        "CREATE TABLE reservations (id INTEGER PRIMARY KEY, table_id INTEGER REFERENCES tables(id), customer_id INTEGER REFERENCES customers(id))",
        "CREATE TABLE orders (id INTEGER PRIMARY KEY, table_id INTEGER REFERENCES tables(id), status VARCHAR(20))",
        "CREATE TABLE order_items (id INTEGER PRIMARY KEY, order_id INTEGER REFERENCES orders(id), item_id INTEGER REFERENCES menu_items(id), quantity INTEGER)",
        "CREATE TABLE bills (id INTEGER PRIMARY KEY, table_id INTEGER REFERENCES tables(id), total NUMERIC(10,2))",
        "CREATE TABLE payment_methods (id INTEGER PRIMARY KEY, name VARCHAR(40))",
        "CREATE TABLE facilities (id INTEGER PRIMARY KEY, restaurant_id INTEGER REFERENCES restaurants(id), name VARCHAR(40))",
        "CREATE TABLE auditoria_externa (id INTEGER PRIMARY KEY, nota TEXT)",
        "INSERT INTO auditoria_externa (id, nota) VALUES (1, 'no me borres')",
        "CREATE TABLE alembic_version (version_num VARCHAR(32) NOT NULL PRIMARY KEY)",
        "INSERT INTO alembic_version (version_num) VALUES ('0003')",
        "INSERT INTO users (id, name) VALUES (1, 'Ana')",
        "INSERT INTO restaurants (id, user_id, name) VALUES (1, 1, 'Vieja Paella')",
        "INSERT INTO menu_items (id, restaurant_id, name) VALUES (1, 1, 'Paella')",
        "INSERT INTO order_items (id, item_id, quantity) VALUES (1, 1, 2)",
    ):
        conn.execute(sa.text(ddl))
engine.dispose()

# 2) La app arranca sobre esa base (con una revisión '0003' ajena anotada en alembic_version, que antes la tumbaba):
#    aplica la 0001, la 0002 y la 0003 y descarta lo antiguo
app = create_app({"DATABASE_URL": url})
with app.app_context():
    insp = sa.inspect(db.engine)
    ok(set(insp.get_table_names()) == V3 | OTHERS, f"tablas tras migrar: {sorted(set(insp.get_table_names()) ^ (V3 | OTHERS))}")
    ok("restaurant_id" in {c["name"] for c in insp.get_columns("orders")}, "orders es ya la tabla nueva")
    ok({"deleted_at", "email", "is_active"} <= {c["name"] for c in insp.get_columns("users")}, "users tiene las columnas v3")
    ok(scalar("SELECT COUNT(*) FROM users") == 0 and scalar("SELECT COUNT(*) FROM restaurants") == 0, "los datos de prueba antiguos se descartan")
    ok(scalar("SELECT nota FROM auditoria_externa") == "no me borres", "la tabla ajena conserva sus datos")
    ok(scalar(f"SELECT version_num FROM {VERSION_TABLE}") == "0003", "versión de esquema 0003 en la tabla de historial propia")
    ok(scalar("SELECT version_num FROM alembic_version") == "0003", "la alembic_version ajena ('0003') no se lee ni se cambia")
    check(directory=MIGRATIONS_DIR)  # lanza un error si los modelos y las migraciones no coinciden
    ok(True, "los modelos y las migraciones coinciden (sin cambios pendientes)")

    # 3) Datos de partida
    ok(scalar("SELECT COUNT(*) FROM privileges") == 16, "16 privilegios")
    ok(names("SELECT code FROM roles WHERE restaurant_id IS NULL ORDER BY id") == ["owner", "manager", "waiter", "cook"], "cuatro roles de sistema")
    ok(scalar("SELECT all_privileges FROM roles WHERE code = 'owner'") in (True, 1), "el propietario tiene todos los privilegios")
    ok(scalar("SELECT COUNT(*) FROM roles WHERE all_privileges AND code <> 'owner'") == 0, "solo el propietario los tiene todos")

    def privileges_of(role):
        return set(names(
            "SELECT p.code FROM privileges p JOIN privilege_role pr ON pr.privilege_id = p.id "
            "JOIN roles r ON r.id = pr.role_id WHERE r.code = '%s'" % role))

    everything = set(names("SELECT code FROM privileges"))
    ok(privileges_of("owner") == set(), "el propietario no necesita filas: usa all_privileges")
    ok(privileges_of("manager") == everything - {"restaurant.manage"}, "el encargado tiene todo menos gestionar el restaurante")
    ok("team.manage" in privileges_of("manager") and "restaurant.manage" not in privileges_of("manager"), "el encargado gestiona el equipo")
    ok(privileges_of("waiter") == {"orders.view", "orders.create", "orders.edit_own", "orders.set_status", "bills.issue", "bills.pay"},
       "privilegios del camarero")
    ok(privileges_of("cook") == {"orders.view", "orders.set_status", "bills.issue"}, "privilegios del cocinero")
    ok(not (privileges_of("waiter") & {"bills.void", "orders.cancel", "menu.manage", "team.manage"}), "el camarero no anula, cancela, edita el menú ni gestiona el equipo")

    # 4) Claves foráneas: no se borra, salvo enlaces puros; set null solo en historial opcional
    fks = {(t, fk["referred_table"], fk["options"].get("ondelete"))
           for t in sa.inspect(db.engine).get_table_names() for fk in sa.inspect(db.engine).get_foreign_keys(t)}
    for expected in [("privilege_role", "privileges", "CASCADE"), ("privilege_role", "roles", "CASCADE"),
                     ("item_categories", "categories", "CASCADE"), ("item_categories", "items", "CASCADE"),
                     ("orders", "tables", "SET NULL"), ("orders", "users", "SET NULL"), ("orders_item", "items", "SET NULL"),
                     ("bills", "tables", "SET NULL"), ("bills", "users", "SET NULL"), ("bill_items", "orders_item", "SET NULL"),
                     ("customers", "users", "SET NULL"), ("tables", "facilities", "SET NULL"),
                     ("tables", "restaurants", None), ("reservations", "tables", None), ("orders_item", "orders", None),
                     ("bill_items", "bills", None), ("items", "restaurants", None), ("users_restaurants_roles", "roles", None),
                     ("menu_schedules", "categories", None)]:
        ok(expected in fks, f"clave foránea {expected}")
    ok(not [f for f in fks if f[2] == "CASCADE" and f[0] not in ("privilege_role", "item_categories")], "CASCADE solo en enlaces puros")

    # 5) Índices únicos parciales (en la base de datos, no solo en los modelos)
    index_names = set()
    for table in sa.inspect(db.engine).get_table_names():
        index_names |= {i["name"] for i in sa.inspect(db.engine).get_indexes(table) if i.get("unique")}
    for expected in ("uq_items_restaurant_name", "uq_categories_restaurant_name", "uq_payment_methods_name", "uq_roles_restaurant_name",
                     "uq_invitations_pending", "uq_users_restaurants_roles_active", "uq_reservations_slot", "uq_customers_user_active"):
        ok(expected in index_names, f"índice único parcial {expected}")
    with db.engine.begin() as conn:
        conn.execute(sa.text("INSERT INTO restaurants (name) VALUES ('R')"))
        conn.execute(sa.text("INSERT INTO items (restaurant_id, name, price) VALUES (1, 'Paella', 14)"))
    ok(fails("INSERT INTO items (restaurant_id, name, price) VALUES (1, 'Paella', 15)"), "dos platos activos con el mismo nombre: rechazado")
    with db.engine.begin() as conn:
        conn.execute(sa.text("UPDATE items SET deleted_at = CURRENT_TIMESTAMP WHERE name = 'Paella'"))
        conn.execute(sa.text("INSERT INTO items (restaurant_id, name, price) VALUES (1, 'Paella', 15)"))
    ok(scalar("SELECT COUNT(*) FROM items WHERE name = 'Paella'") == 2, "con el anterior archivado, el nombre vuelve a estar libre")
    with db.engine.begin() as conn:
        conn.execute(sa.text("INSERT INTO tables (restaurant_id, name, capacity) VALUES (1, 'M1', 4)"))
        conn.execute(sa.text("INSERT INTO customers (name) VALUES ('Luis')"))
        conn.execute(sa.text("INSERT INTO reservations (table_id, customer_id, date, time) VALUES (1, 1, '2099-01-01', '21:00:00')"))
    ok(fails("INSERT INTO reservations (table_id, customer_id, date, time) VALUES (1, 1, '2099-01-01', '21:00:00')"), "doble reserva de la misma franja: rechazada")
    with db.engine.begin() as conn:
        conn.execute(sa.text("UPDATE reservations SET status = 'cancelada'"))
        conn.execute(sa.text("INSERT INTO reservations (table_id, customer_id, date, time) VALUES (1, 1, '2099-01-01', '21:00:00')"))
    ok(scalar("SELECT COUNT(*) FROM reservations") == 2, "tras cancelar, la franja se puede reservar de nuevo")

    # 6) Valores por defecto en la base de datos (inserciones sin esas columnas)
    with db.engine.begin() as conn:
        conn.execute(sa.text("INSERT INTO users (username) VALUES ('Ana')"))
        conn.execute(sa.text("INSERT INTO categories (restaurant_id, name) VALUES (1, 'Entrantes')"))
    ok(scalar("SELECT is_active FROM users") in (True, 1), "users.is_active por defecto: verdadero")
    ok(scalar("SELECT necesita_cocina FROM items WHERE price = 15") in (True, 1) and scalar("SELECT active FROM items WHERE price = 15") in (True, 1),
       "items.necesita_cocina y active por defecto: verdadero")
    ok((scalar("SELECT position FROM categories"), scalar("SELECT active FROM categories") in (True, 1), scalar("SELECT visible_menu FROM categories") in (True, 1)) == (0, True, True),
       "categories: position 0, active y visible_menu verdaderos")
    ok(scalar("SELECT timezone FROM restaurants") == "Europe/Madrid", "restaurants.timezone por defecto")
    ok(scalar("SELECT status FROM reservations ORDER BY id LIMIT 1") == "cancelada" and scalar("SELECT created_at FROM reservations LIMIT 1") is not None, "fechas de creación automáticas")
    ok(fails("INSERT INTO users (username, email) VALUES ('Otra', NULL), ('Otra', NULL), ('X', 'a@b'), ('Y', 'a@b')"), "email único (varios nulos sí)")

# 7) Reiniciar sobre la misma base no hace nada ni falla
create_app({"DATABASE_URL": url})
ok(True, "segundo arranque sobre la misma base")

# 8) El caso real de Render: una base que ya está en la v2 (revisión 0001) con datos. La 0002 los descarta, deja la v3 y
#    no toca la tabla ajena.
with app.app_context():
    downgrade(directory=MIGRATIONS_DIR, revision="0001")
    insp = sa.inspect(db.engine)
    ok(set(insp.get_table_names()) == V2 | OTHERS, f"downgrade a 0001 deja el esquema v2: {sorted(set(insp.get_table_names()) ^ (V2 | OTHERS))}")
    ok(scalar(f"SELECT version_num FROM {VERSION_TABLE}") == "0001", "versión 0001")
    with db.engine.begin() as conn:
        conn.execute(sa.text("INSERT INTO users (username) VALUES ('Usuario de la v2')"))
        conn.execute(sa.text("INSERT INTO restaurants (name) VALUES ('Restaurante de la v2')"))
    upgrade(directory=MIGRATIONS_DIR)
    ok(set(sa.inspect(db.engine).get_table_names()) == V3 | OTHERS, "upgrade desde la v2 deja el esquema v3")
    ok(scalar("SELECT COUNT(*) FROM users") == 0 and scalar("SELECT COUNT(*) FROM restaurants") == 0, "los datos de la v2 se descartan")
    ok(scalar("SELECT COUNT(*) FROM roles") == 4 and scalar("SELECT COUNT(*) FROM privileges") == 16, "y los datos de partida se vuelven a crear")
    ok(scalar("SELECT nota FROM auditoria_externa") == "no me borres", "la tabla ajena sigue intacta")
    check(directory=MIGRATIONS_DIR)
    ok(True, "sin cambios pendientes tras el upgrade")

# 10) La 0003 CONSERVA los datos (la 0002 fue la última que reinicia): una base en la 0002 con datos pasa a la 0003 sin
#     perder nada, el cocinero queda como rol «solo cocina» y los horarios de la carta se validan en la base de datos.
with app.app_context():
    downgrade(directory=MIGRATIONS_DIR, revision="0002")
    ok(scalar(f"SELECT version_num FROM {VERSION_TABLE}") == "0002" and "menu_schedules" not in sa.inspect(db.engine).get_table_names()
       and "kitchen_only" not in {c["name"] for c in sa.inspect(db.engine).get_columns("roles")}, "downgrade a 0002: sin tabla de horarios ni columna kitchen_only")
    with db.engine.begin() as conn:
        for statement in (
            "INSERT INTO users (username, email) VALUES ('Ana', 'ana@ejemplo.com')",
            "INSERT INTO restaurants (name) VALUES ('La Paella')",
            "INSERT INTO tables (restaurant_id, name, capacity) VALUES (1, 'Mesa 1', 4)",
            "INSERT INTO items (restaurant_id, name, price) VALUES (1, 'Paella', 14)",
            "INSERT INTO categories (restaurant_id, name) VALUES (1, 'Principales')",
        ):
            conn.execute(sa.text(statement))
    upgrade(directory=MIGRATIONS_DIR)
    ok(scalar(f"SELECT version_num FROM {VERSION_TABLE}") == "0003", "upgrade a la 0003")
    ok([scalar("SELECT COUNT(*) FROM users"), scalar("SELECT COUNT(*) FROM restaurants"), scalar("SELECT COUNT(*) FROM tables"),
        scalar("SELECT COUNT(*) FROM items"), scalar("SELECT COUNT(*) FROM categories")] == [1, 1, 1, 1, 1], "los datos siguen ahí tras la 0003")
    ok(scalar("SELECT name FROM items") == "Paella" and scalar("SELECT email FROM users") == "ana@ejemplo.com", "y con su contenido")
    ok(scalar("SELECT COUNT(*) FROM roles") == 4 and scalar("SELECT COUNT(*) FROM privilege_role") == 24,
       f"los roles y privilegios de partida siguen (roles {scalar('SELECT COUNT(*) FROM roles')}, enlaces {scalar('SELECT COUNT(*) FROM privilege_role')})")
    ok(names("SELECT code FROM roles WHERE kitchen_only ORDER BY id") == ["cook"], "solo el cocinero es «solo cocina»")
    ok(scalar("SELECT COUNT(*) FROM roles WHERE NOT kitchen_only") == 3, "y los demás roles no")
    with db.engine.begin() as conn:
        conn.execute(sa.text("INSERT INTO menu_schedules (category_id) VALUES (1)"))
    ok(scalar("SELECT days FROM menu_schedules") == 127 and scalar("SELECT created_at FROM menu_schedules") is not None, "horario por defecto: todos los días")
    ok(fails("INSERT INTO menu_schedules (category_id, days) VALUES (1, 0)"), "días 0: rechazado")
    ok(fails("INSERT INTO menu_schedules (category_id, days) VALUES (1, 128)"), "días 128: rechazado")
    ok(fails("INSERT INTO menu_schedules (category_id, starts_at, ends_at) VALUES (1, '12:00:00', '10:00:00')"), "inicio posterior al fin: rechazado")
    ok(fails("INSERT INTO menu_schedules (category_id, starts_at, ends_at) VALUES (1, '10:00:00', '10:00:00')"), "inicio igual al fin: rechazado")
    ok(fails("INSERT INTO menu_schedules (category_id) VALUES (999)"), "categoría que no existe: rechazado")
    with db.engine.begin() as conn:
        conn.execute(sa.text("INSERT INTO menu_schedules (category_id, days, starts_at) VALUES (1, 31, '08:00:00')"))
    ok(scalar("SELECT COUNT(*) FROM menu_schedules") == 2, "horarios con solo inicio o solo fin son válidos")
    check(directory=MIGRATIONS_DIR)
    ok(True, "sin cambios pendientes tras la 0003")

# 9) Ida y vuelta completa
with app.app_context():
    downgrade(directory=MIGRATIONS_DIR, revision="base")
    ok(set(sa.inspect(db.engine).get_table_names()) <= {VERSION_TABLE} | OTHERS, "downgrade a base deja la base vacía (salvo las tablas ajenas)")
    upgrade(directory=MIGRATIONS_DIR)
    ok(set(sa.inspect(db.engine).get_table_names()) == V3 | OTHERS, "upgrade tras downgrade")
    ok(scalar("SELECT COUNT(*) FROM roles") == 4, "datos de partida tras la ida y vuelta")
    ok(scalar("SELECT version_num FROM alembic_version") == "0003", "y la alembic_version ajena sigue como estaba")

print(f"OK: {passed} comprobaciones")
