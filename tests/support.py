"""Lo común de las pruebas de la API: la app, un cliente que dice «quién actúa» en cada petición (cabecera X-User-Id,
como hará la app) y atajos para montar escenarios. Cada archivo de pruebas se ejecuta por separado, con su base de
datos (SQLite temporal, o la vacía que indique TEST_DATABASE_URL con el argumento «postgres»)."""
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from backend import create_app  # noqa: E402
from backend.access.service import add_member  # noqa: E402,F401
from backend.core.extensions import db  # noqa: E402,F401
from backend.models import (Bill, BillItem, Category, Customer, Facility, Invitation, Item, ItemCategory,  # noqa: E402,F401
                            Membership, MenuSchedule, Order, OrderItem, PaymentMethod, Reservation, Restaurant,
                            RestaurantTable, Role, User)

kind = sys.argv[1] if len(sys.argv) > 1 else "sqlite"
if kind == "sqlite":
    url = "sqlite:///" + os.path.join(tempfile.mkdtemp(), "test.db")
else:
    url = os.environ["TEST_DATABASE_URL"]

app = create_app({"DATABASE_URL": url})
c = app.test_client()
STATE = {"passed": 0}
FUTURE, PAST = "2099-05-01", "2000-01-01"
NOBODY = False  # as_=NOBODY: petición sin usuario (como la app de clientes)
ACTOR = [None]  # quién actúa por defecto
OWNERS = {}  # id del restaurante -> su propietario (los atajos new_item, new_table... actúan como él)


def check(label, cond, extra=""):
    if not cond:
        print(f"  FALLO: {label} {extra}")
        sys.exit(1)
    STATE["passed"] += 1


def act(who):
    """A partir de ahora las peticiones las hace esta persona (un id, o un escenario de new_world)."""
    ACTOR[0] = who["user"] if isinstance(who, dict) else who


def _headers(as_):
    who = ACTOR[0] if as_ is None else as_
    return {"X-User-Id": str(who)} if who else {}


def post(path, as_=None, **payload):
    return c.post(path, json=payload, headers=_headers(as_))


def patch(path, as_=None, **payload):
    return c.patch(path, json=payload, headers=_headers(as_))


def put(path, as_=None, **payload):
    return c.put(path, json=payload, headers=_headers(as_))


def get(path, as_=None):
    return c.get(path, headers=_headers(as_))


def delete(path, as_=None):
    return c.delete(path, headers=_headers(as_))


def err(resp, status, fragment=""):
    return resp.status_code == status and fragment in (resp.get_json() or {}).get("error", "")


def row(model, ident):
    """Lee una fila directamente de la base (también las archivadas)."""
    with app.app_context():
        obj = db.session.get(model, ident)
        if obj is not None:
            db.session.expunge(obj)
        return obj


def count(model, *criteria):
    with app.app_context():
        return model.query.filter(*criteria).count()


# --- atajos para montar escenarios ---------------------------------------------------------------------------
_n = [0]


def unique(prefix):
    _n[0] += 1
    return f"{prefix} {_n[0]}"


def new_user(name=None, email=None):
    payload = {"username": name or unique("Persona")}
    if email:
        payload["email"] = email
    return post("/api/users", as_=NOBODY, **payload).get_json()["id"]


def new_restaurant(uid, name=None, **extra):
    rid = post(f"/api/users/{uid}/restaurants", as_=uid, name=name or unique("Restaurante"), **extra).get_json()["id"]
    OWNERS[rid] = uid
    return rid


def new_table(rid, name=None, capacity=4, **extra):
    return post(f"/api/restaurants/{rid}/tables", as_=OWNERS[rid], name=name or unique("Mesa"), capacity=capacity, **extra).get_json()["id"]


def new_item(rid, name=None, price=2.5, **extra):
    return post(f"/api/restaurants/{rid}/menu", as_=OWNERS[rid], name=name or unique("Plato"), price=price, **extra).get_json()["id"]


def new_method(rid, name="Efectivo"):
    return post(f"/api/restaurants/{rid}/payment-methods", as_=OWNERS[rid], name=name).get_json()["id"]


def new_customer(name=None):
    return post("/api/customers", as_=NOBODY, name=name or unique("Cliente")).get_json()["id"]


def new_world(switch=True):
    """Un restaurante completo y aislado: propietario, mesa, dos platos y un método de pago.
    Con switch (por defecto), a partir de ahora las peticiones las hace ese propietario."""
    w = {"user": new_user()}
    w["restaurant"] = new_restaurant(w["user"])
    w["table"] = new_table(w["restaurant"])
    w["cana"] = new_item(w["restaurant"], "Caña", 2.5)
    w["paella"] = new_item(w["restaurant"], "Paella", 14)
    w["method"] = new_method(w["restaurant"])
    if switch:
        act(w)
    return w


def role_id(code):
    with app.app_context():
        return Role.query.filter_by(code=code, restaurant_id=None).one().id


def staff(w, role, name=None, email=None):
    """Añade a un restaurante una persona nueva con un rol de sistema (owner, manager, waiter, cook), sin pasar por
    invitaciones, y devuelve su id. El usuario que añade es el propietario del escenario."""
    uid = new_user(name or unique(role), email)
    r = post(f"/api/restaurants/{w['restaurant']}/team", as_=w["user"], user_id=uid, role_id=role_id(role))
    assert r.status_code == 201, r.get_json()
    return uid


def order(w, items, table=None, as_=None, **extra):
    """Crea una comanda y devuelve la respuesta. items = [(plato, cantidad)] o [(plato, cantidad, notas)]."""
    entries = []
    for entry in items:
        d = {"item_id": entry[0], "quantity": entry[1]}
        if len(entry) > 2:
            d["notes"] = entry[2]
        entries.append(d)
    return post(f"/api/tables/{table or w['table']}/orders", as_=as_ if as_ is not None else w["user"], items=entries, **extra)


def line_ids(order_json):
    return [line["id"] for line in order_json["lines"]]


def table_status(w, table=None):
    tables = get(f"/api/restaurants/{w['restaurant']}/tables", as_=NOBODY).get_json()
    return {t["id"]: t["status"] for t in tables}.get(table or w["table"])


def finish():
    print(f"OK: {STATE['passed']} comprobaciones")
