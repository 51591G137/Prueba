"""SQLAlchemy 2.0 base, portable types, engine factory, and Alembic migration runner."""

from pathlib import Path

import sqlalchemy as sa
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, MetaData, event, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.pool import StaticPool

from .config import BACKEND_ROOT

VERSION_TABLE = "alembic_version_mi_restaurante"

NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    """Declarative base with deterministic constraint naming."""

    metadata = MetaData(naming_convention=NAMING_CONVENTION)


JSON_PORTABLE = sa.JSON().with_variant(JSONB(), "postgresql")


@event.listens_for(Engine, "connect")
def _sqlite_foreign_keys(dbapi_connection: object, _record: object) -> None:
    """Enable SQLite foreign keys so CASCADE and RESTRICT match PostgreSQL."""
    if type(dbapi_connection).__module__.startswith("sqlite3"):
        cursor = dbapi_connection.cursor()  # type: ignore[attr-defined]
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


def skip_foreign_tables(
    _obj: object,
    _name: str | None,
    type_: str,
    reflected: bool,
    compare_to: object,
) -> bool:
    """Ignore tables not managed by our SQLAlchemy metadata during Alembic autogenerate."""
    return not (type_ == "table" and reflected and compare_to is None)


def partial_unique(name: str, *columns: str, where: str) -> sa.Index:
    """Create a partial unique index compatible with both PostgreSQL and SQLite."""
    clause = text(where)
    return sa.Index(name, *columns, unique=True, postgresql_where=clause, sqlite_where=clause)


def create_db_engine(database_url: str) -> Engine:
    """Create a SQLAlchemy Engine configured for PostgreSQL or SQLite."""
    kwargs: dict[str, object] = {"pool_pre_ping": True}
    if database_url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False}
        if database_url in ("sqlite://", "sqlite:///:memory:"):
            kwargs["poolclass"] = StaticPool
    return sa.create_engine(database_url, **kwargs)


def create_session_factory(engine: Engine) -> sessionmaker[Session]:
    """Create a bound SQLAlchemy sessionmaker."""
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def run_migrations(engine: Engine, migrations_dir: Path | None = None) -> None:
    """Run Alembic migrations up to head using the provided engine."""
    target_dir = migrations_dir or (BACKEND_ROOT / "migrations")
    alembic_ini = target_dir.parent / "alembic.ini"
    cfg = Config(str(alembic_ini)) if alembic_ini.is_file() else Config()
    cfg.set_main_option("script_location", str(target_dir))
    cfg.set_main_option("sqlalchemy.url", engine.url.render_as_string(hide_password=False).replace("%", "%%"))
    with engine.begin() as connection:
        cfg.attributes["connection"] = connection
        command.upgrade(cfg, "head")
