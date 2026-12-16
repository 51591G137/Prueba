"""Alembic migration tests: legacy cleanup, V3 schema parity, seeds, FKs, partial uniques, and round-trips."""

from pathlib import Path
from typing import Any

import sqlalchemy as sa
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext

import app.models  # noqa: F401
from app.core.config import BACKEND_ROOT
from app.core.database import VERSION_TABLE, Base, create_db_engine, run_migrations, skip_foreign_tables

OTHERS = {"auditoria_externa", "alembic_version"}
V2 = {
    VERSION_TABLE,
    "bills",
    "customers",
    "items",
    "orders",
    "orders_item",
    "payment_methods",
    "reservations",
    "restaurants",
    "tables",
    "users",
    "users_restaurants",
}
V3 = {
    VERSION_TABLE,
    "bill_items",
    "bills",
    "categories",
    "customers",
    "facilities",
    "invitations",
    "item_categories",
    "items",
    "menu_schedules",
    "orders",
    "orders_item",
    "payment_methods",
    "privilege_role",
    "privileges",
    "reservations",
    "restaurants",
    "roles",
    "tables",
    "users",
    "users_restaurants_roles",
}


def _alembic_cfg(engine: sa.Engine) -> Config:
    migrations_dir: Path = BACKEND_ROOT / "migrations"
    cfg = Config(str(BACKEND_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(migrations_dir))
    cfg.set_main_option("sqlalchemy.url", engine.url.render_as_string(hide_password=False).replace("%", "%%"))
    return cfg


def test_migrations_full_lifecycle_and_parity(db_url: str) -> None:
    """Verify legacy V1 cleanup, foreign table preservation, seeds, FKs, partial uniques, and round-trips."""
    engine = create_db_engine(db_url)
    try:
        # 1. Seed legacy V1 remnants + foreign tables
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

        # 2. Run migrations -> V3 schema, foreign tables untouched
        run_migrations(engine)
        insp = sa.inspect(engine)
        assert set(insp.get_table_names()) == V3 | OTHERS

        def scalar(sql: str) -> Any:
            with engine.connect() as conn:
                return conn.execute(sa.text(sql)).scalar()

        def fails(sql: str) -> bool:
            try:
                with engine.begin() as conn:
                    conn.execute(sa.text(sql))
                return False
            except sa.exc.IntegrityError:
                return True

        def names(sql: str) -> list[str]:
            with engine.connect() as conn:
                return [str(r[0]) for r in conn.execute(sa.text(sql))]

        assert scalar("SELECT COUNT(*) FROM users") == 0
        assert scalar("SELECT nota FROM auditoria_externa") == "no me borres"
        assert scalar(f"SELECT version_num FROM {VERSION_TABLE}") == "0004"
        assert scalar("SELECT version_num FROM alembic_version") == "0003"

        # Zero pending schema diffs against Base.metadata
        with engine.connect() as conn:
            mc = MigrationContext.configure(
                conn,
                opts={"include_object": skip_foreign_tables, "version_table": VERSION_TABLE},
            )
            diffs = compare_metadata(mc, Base.metadata)
            assert diffs == [], f"Unexpected schema drift: {diffs}"

        # 3. Seeded roles and privileges
        assert scalar("SELECT COUNT(*) FROM privileges") == 16
        assert names("SELECT code FROM roles WHERE restaurant_id IS NULL ORDER BY id") == [
            "owner",
            "manager",
            "waiter",
            "cook",
        ]
        assert scalar("SELECT all_privileges FROM roles WHERE code = 'owner'") in (True, 1)
        assert names("SELECT code FROM roles WHERE kitchen_only ORDER BY id") == ["cook"]
        assert scalar("SELECT COUNT(*) FROM roles WHERE NOT kitchen_only") == 3

        # 4. FK rules: CASCADE only on pure link tables
        fks = {
            (t, fk["referred_table"], fk["options"].get("ondelete"))
            for t in insp.get_table_names()
            for fk in insp.get_foreign_keys(t)
        }
        assert not [f for f in fks if f[2] == "CASCADE" and f[0] not in ("privilege_role", "item_categories")]

        # 5. Partial unique indexes enforced in DB
        index_names: set[str] = set()
        for table in insp.get_table_names():
            index_names |= {str(i["name"]) for i in insp.get_indexes(table) if i.get("unique") and i.get("name")}
        for expected in (
            "uq_items_restaurant_name",
            "uq_categories_restaurant_name",
            "uq_payment_methods_name",
            "uq_roles_restaurant_name",
            "uq_invitations_pending",
            "uq_users_restaurants_roles_active",
            "uq_reservations_slot",
            "uq_customers_user_active",
        ):
            assert expected in index_names

        with engine.begin() as conn:
            conn.execute(sa.text("INSERT INTO restaurants (name) VALUES ('R')"))
            conn.execute(sa.text("INSERT INTO items (restaurant_id, name, price) VALUES (1, 'Paella', 14)"))
        assert fails("INSERT INTO items (restaurant_id, name, price) VALUES (1, 'Paella', 15)")
        with engine.begin() as conn:
            conn.execute(sa.text("UPDATE items SET deleted_at = CURRENT_TIMESTAMP WHERE name = 'Paella'"))
            conn.execute(sa.text("INSERT INTO items (restaurant_id, name, price) VALUES (1, 'Paella', 15)"))
        assert scalar("SELECT COUNT(*) FROM items WHERE name = 'Paella'") == 2

        # 6. Idempotent re-run & downgrade/upgrade round-trip
        run_migrations(engine)
        cfg = _alembic_cfg(engine)
        with engine.begin() as conn:
            cfg.attributes["connection"] = conn
            command.downgrade(cfg, "0002")
            assert conn.execute(sa.text(f"SELECT version_num FROM {VERSION_TABLE}")).scalar() == "0002"
            command.downgrade(cfg, "0001")
            assert set(sa.inspect(conn).get_table_names()) == V2 | OTHERS
            command.upgrade(cfg, "head")
            assert set(sa.inspect(conn).get_table_names()) == V3 | OTHERS
            command.downgrade(cfg, "base")
            assert set(sa.inspect(conn).get_table_names()) <= {VERSION_TABLE} | OTHERS
            command.upgrade(cfg, "head")
            assert set(sa.inspect(conn).get_table_names()) == V3 | OTHERS
            assert scalar("SELECT version_num FROM alembic_version") == "0003"
            assert scalar(f"SELECT version_num FROM {VERSION_TABLE}") == "0004"

        # 7. Migration 0004 preserves data & enforces menu_schedules constraints
        with engine.begin() as conn:
            cfg.attributes["connection"] = conn
            command.downgrade(cfg, "0003")
            assert "menu_schedules" not in sa.inspect(conn).get_table_names()
            assert "kitchen_only" not in {c["name"] for c in sa.inspect(conn).get_columns("roles")}
            conn.execute(sa.text("INSERT INTO users (username, email) VALUES ('Ana', 'ana@mig.com')"))
            rid = conn.execute(sa.text("INSERT INTO restaurants (name) VALUES ('La Paella') RETURNING id")).scalar_one()
            conn.execute(
                sa.text("INSERT INTO categories (restaurant_id, name) VALUES (:rid, 'Desayunos')"), {"rid": rid}
            )
            command.upgrade(cfg, "head")

        assert scalar("SELECT COUNT(*) FROM users WHERE email = 'ana@mig.com'") == 1
        assert scalar("SELECT COUNT(*) FROM privilege_role") == 24
        assert names("SELECT code FROM roles WHERE kitchen_only ORDER BY id") == ["cook"]
        cat_id = scalar("SELECT id FROM categories WHERE name = 'Desayunos'")
        assert fails(f"INSERT INTO menu_schedules (category_id, days) VALUES ({cat_id}, 0)")
        assert fails(f"INSERT INTO menu_schedules (category_id, days) VALUES ({cat_id}, 128)")
        assert fails(
            f"INSERT INTO menu_schedules (category_id, starts_at, ends_at) VALUES ({cat_id}, '12:00:00', '10:00:00')"
        )
        assert fails("INSERT INTO menu_schedules (category_id) VALUES (99999)")
        with engine.begin() as conn:
            conn.execute(
                sa.text(f"INSERT INTO menu_schedules (category_id, days, starts_at) VALUES ({cat_id}, 31, '08:00:00')")
            )
        assert scalar("SELECT COUNT(*) FROM menu_schedules") == 1
    finally:
        engine.dispose()
