"""Configuración que viene del entorno (variables de Render, tu .env, etc.)."""
import os


def load_dotenv(project_root):
    """Load key=value pairs from .env into os.environ without overwriting existing vars."""
    env_path = os.path.join(project_root, ".env")
    if not os.path.isfile(env_path):
        return
    with open(env_path, encoding="utf-8") as fh:
        for raw in fh:
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            if line.startswith("export "):
                line = line[7:].lstrip()
            if "=" not in line:
                continue
            key, value = line.split("=", 1)
            key = key.strip()
            value = value.strip()
            if len(value) >= 2 and value[0] == value[-1] and value[0] in ('"', "'"):
                value = value[1:-1]
            if key:
                os.environ.setdefault(key, value)


def normalize_url(url):
    """Render y otros proveedores dan a veces 'postgres://', formato que SQLAlchemy ya no acepta."""
    url = url.strip()
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    return url


def database_url(project_root):
    """URL de la base de datos.

    En el plan gratuito de Render el disco se borra cada vez que el servicio se duerme,
    así que para conservar los datos hay que poner un Postgres en la variable DATABASE_URL.
    Sin ella se usa un SQLite local: sirve para desarrollar, pero en Render sería temporal.
    """
    url = normalize_url(os.environ.get("DATABASE_URL", ""))
    return url or "sqlite:///" + os.path.join(project_root, "app.db")
