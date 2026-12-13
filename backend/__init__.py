"""Mi Restaurante: backend Flask organizado en módulos.

Cada carpeta es un módulo con sus tres piezas:
  models.py   tablas de la base de datos
  service.py  reglas de negocio (lo que se puede y no se puede hacer)
  routes.py   direcciones de la API (traducen HTTP a llamadas al servicio)
La carpeta core/ tiene lo común: base de datos, errores y validación.
"""
import os

from flask import Flask
from flask_migrate import upgrade

from .core.config import database_url, load_dotenv, normalize_url
from .core.errors import register_error_handlers
from .core.extensions import db, migrate, skip_foreign_tables

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MIGRATIONS_DIR = os.path.join(ROOT, "migrations")

# El historial de migraciones de esta app vive en su propia tabla, no en la «alembic_version» que Alembic usa por defecto.
# Así, otra app (u otro juego de migraciones) que haya usado la misma base de datos no puede confundir el arranque:
# Alembic solo mira esta tabla y nunca se encuentra con una revisión que no conoce.
VERSION_TABLE = "alembic_version_mi_restaurante"


def create_app(overrides=None):
    """Crea la aplicación. 'overrides' (DATABASE_URL, AUTO_MIGRATE) sirve para las pruebas."""
    load_dotenv(ROOT)
    overrides = overrides or {}
    app = Flask(__name__, static_folder=os.path.join(ROOT, "static"), static_url_path="/static")
    app.config["SQLALCHEMY_DATABASE_URI"] = normalize_url(overrides["DATABASE_URL"]) if overrides.get("DATABASE_URL") else database_url(ROOT)
    app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {"pool_pre_ping": True}

    # ponytail: SECRET_KEY required in prod, fixed fallback only for local dev
    secret = overrides.get("SECRET_KEY") or os.environ.get("SECRET_KEY")
    if not secret:
        if os.environ.get("RENDER"):
            raise RuntimeError("SECRET_KEY env var is required in production")
        secret = "dev-secret-key-NOT-FOR-PRODUCTION"
    app.config["SECRET_KEY"] = secret

    # ponytail: harden session cookies for HTTPS in prod (Render)
    app.config["SESSION_COOKIE_SECURE"] = bool(os.environ.get("RENDER"))
    app.config["SESSION_COOKIE_HTTPONLY"] = True
    app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

    db.init_app(app)
    migrate.init_app(
        app, db, directory=MIGRATIONS_DIR, render_as_batch=True, include_object=skip_foreign_tables, version_table=VERSION_TABLE
    )

    from . import models  # noqa: F401  (registra las tablas)
    from .routes import register_blueprints

    register_error_handlers(app)
    register_blueprints(app)

    @app.after_request
    def revalidate_pages(response):
        """Las páginas y sus scripts se revalidan siempre (el servidor contesta «sin cambios» si no hay novedades).
        Así, tras desplegar una versión, ni el navegador ni la app Android siguen con un JavaScript antiguo que llamaría
        a la API de antes."""
        if response.mimetype in ("text/html", "text/css", "text/javascript", "application/javascript"):
            response.headers["Cache-Control"] = "no-cache"
        return response

    # Al arrancar se aplican las migraciones pendientes (ver migrations/versions/).
    # AUTO_MIGRATE=0 lo desactiva.
    if overrides.get("AUTO_MIGRATE", os.environ.get("AUTO_MIGRATE", "1") != "0"):
        with app.app_context():
            upgrade(directory=MIGRATIONS_DIR)
    return app
