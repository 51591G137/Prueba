"""Pruebas de la API v3: reglas de negocio, validaciones, archivado en vez de borrado, estado por plato,
cobro plato a plato, reservas y cuentas.

Desde la raíz del repositorio:
    python tests/test_api.py                    # con una base SQLite temporal
    TEST_DATABASE_URL=postgresql://usuario:clave@host/base_vacia python tests/test_api.py postgres
(con Postgres la base debe estar VACÍA; además se prueban reservas, facturas y cobros simultáneos)
"""
import os
import sys
import tempfile
import threading
from collections import Counter
from datetime import datetime, timedelta, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from sqlalchemy.exc import IntegrityError  # noqa: E402

from backend import create_app  # noqa: E402
from backend.access.service import add_member  # noqa: E402
from backend.core.extensions import db  # noqa: E402
from backend.models import (Bill, BillItem, Customer, Item, Membership, Order, OrderItem, PaymentMethod,  # noqa: E402
                            Reservation, Restaurant, RestaurantTable, Role, User)
from backend.reservations.service import local_now  # noqa: E402

kind = sys.argv[1] if len(sys.argv) > 1 else "sqlite"
if kind == "sqlite":
    url = "sqlite:///" + os.path.join(tempfile.mkdtemp(), "test.db")
else:
    url = os.environ["TEST_DATABASE_URL"]

app = create_app({"DATABASE_URL": url})
c = app.test_client()
passed = 0
FUTURE, PAST = "2099-05-01", "2000-01-01"


def check(label, cond, extra=""):
    global passed
    if not cond:
        print(f"  FALLO: {label} {extra}")
        sys.exit(1)
    passed += 1


def post(path, **payload):
    return c.post(path, json=payload)


def patch(path, **payload):
    return c.patch(path, json=payload)


def get(path):
    return c.get(path)


def delete(path):
    return c.delete(path)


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


def new_user(name=None, email=None, password="password123"):
    _n[0] += 1
    payload = {
        "username": name or f"Persona {_n[0]}",
        "email": email or f"persona{_n[0]}@ejemplo.com",
        "password": password,
    }
    return post("/api/users", **payload).get_json()["id"]


def new_restaurant(uid, name=None, **extra):
    return post(f"/api/users/{uid}/restaurants", name=name or unique("Restaurante"), **extra).get_json()["id"]


def new_table(rid, name=None, capacity=4):
    return post(f"/api/restaurants/{rid}/tables", name=name or unique("Mesa"), capacity=capacity).get_json()["id"]


def new_item(rid, name=None, price=2.5, **extra):
    return post(f"/api/restaurants/{rid}/menu", name=name or unique("Plato"), price=price, **extra).get_json()["id"]


def new_method(rid, name="Efectivo"):
    return post(f"/api/restaurants/{rid}/payment-methods", name=name).get_json()["id"]


def new_customer(name=None):
    return post("/api/customers", name=name or unique("Cliente")).get_json()["id"]


def new_world():
    """Un restaurante completo y aislado: propietario, mesa, dos platos y un método de pago."""
    w = {"user": new_user()}
    w["restaurant"] = new_restaurant(w["user"])
    w["table"] = new_table(w["restaurant"])
    w["cana"] = new_item(w["restaurant"], "Caña", 2.5)
    w["paella"] = new_item(w["restaurant"], "Paella", 14)
    w["method"] = new_method(w["restaurant"])
    return w


def order(w, items, table=None, **extra):
    """Crea una comanda y devuelve la respuesta. items = [(plato, cantidad)] o [(plato, cantidad, notas)]."""
    entries = []
    for entry in items:
        d = {"item_id": entry[0], "quantity": entry[1]}
        if len(entry) > 2:
            d["notes"] = entry[2]
        entries.append(d)
    return post(f"/api/tables/{table or w['table']}/orders", user_id=w["user"], items=entries, **extra)


def line_ids(order_json):
    return [line["id"] for line in order_json["lines"]]


def table_status(w, table=None):
    tables = get(f"/api/restaurants/{w['restaurant']}/tables").get_json()
    return {t["id"]: t["status"] for t in tables}.get(table or w["table"])


print(f"== API v3 sobre {kind}")

# --- páginas y errores -----------------------------------------------------------------------------------------
for path in ("/", "/restaurante/", "/cliente/", "/health"):
    check(f"GET {path}", get(path).status_code == 200)
for path in ("/", "/restaurante/", "/static/js/restaurant/main.js", "/static/css/base.css"):
    check(f"{path} se revalida siempre (sin JavaScript antiguo en caché)", get(path).headers.get("Cache-Control") == "no-cache")
check("ruta API inexistente -> JSON", err(get("/api/nada"), 404, "No encontrado"))
check("método no permitido -> JSON", delete("/api/users").status_code == 405)

# --- usuarios y autenticación ----------------------------------------------------------------------------------
check("listar usuarios sin auth -> 401", get("/api/users").status_code == 401)
check("ver usuario sin auth -> 401", get("/api/users/1").status_code == 401)
ana = post("/api/users", username="  Ana  ", email="  ANA@Ejemplo.COM ", password="passwordAna123").get_json()
check("crear usuario (sin email ni contraseña en la respuesta)", ana == {"id": 1, "username": "Ana"}, ana)
with app.app_context():
    check("el email se guarda en minúsculas", db.session.get(User, 1).email == "ana@ejemplo.com")
    check("is_active por defecto", db.session.get(User, 1).is_active is True)
ana_login = post("/api/auth/login", email="ANA@Ejemplo.COM", password="passwordAna123")
check("login Ana por email (case-insensitive) devuelve token Bearer", ana_login.status_code == 200 and "token" in ana_login.get_json())
auth_headers = {"Authorization": f"Bearer {ana_login.get_json()['token']}"}
check("username obligatorio", err(post("/api/users", username="", email="u1@ejemplo.com", password="password123"), 400, "obligatorio"))
check("username largo", err(post("/api/users", username="x" * 81, email="u2@ejemplo.com", password="password123"), 400, "80"))
check("email obligatorio", err(post("/api/users", username="SinEmail", password="password123"), 400, "email"))
check("contraseña obligatoria", err(post("/api/users", username="SinPass", email="sinpass@ejemplo.com"), 400, "obligatorio"))
check("contraseña corta", err(post("/api/users", username="Corta", email="corta@ejemplo.com", password="123"), 400, "8"))
check("email duplicado (otra capitalización)", err(post("/api/users", username="Otra", email="ANA@ejemplo.com", password="password123"), 409, "email"))
check("email no válido", err(post("/api/users", username="Otra", email="sin-arroba", password="password123"), 400, "email"))
check("dos usuarios con el mismo nombre para mostrar son válidos (ADR-007)",
      post("/api/users", username="Carlos", email="carlos1@ejemplo.com", password="password123").status_code == 201
      and post("/api/users", username="Carlos", email="carlos2@ejemplo.com", password="password123").status_code == 201)
check("get usuario", get("/api/users/1").get_json() == ana)
r = patch("/api/users/1", username="Ana María")
check("renombrar usuario", r.status_code == 200 and r.get_json()["username"] == "Ana María")
check("renombrar con nombre vacío", err(patch("/api/users/1", username=" "), 400))
check("renombrar usuario inexistente", patch("/api/users/999", username="x").status_code == 404)
bea = new_user("Bea", "bea@ejemplo.com")
check("cambiar email a uno ajeno", err(patch(f"/api/users/{bea}", email="ANA@ejemplo.com"), 409, "email"))
check("cambiar email a uno libre", patch(f"/api/users/{bea}", email="Bea2@Ejemplo.com").status_code == 200)
check("listar usuarios", {u["id"] for u in get("/api/users").get_json()} >= {1, bea})

# auth: Bearer header, logout, password reset y revocación tras eliminar cuenta
check("login contraseña incorrecta -> 401", err(post("/api/auth/login", email="ana@ejemplo.com", password="wrong"), 401, "incorrectos"))
check("login email inexistente -> 401", err(post("/api/auth/login", email="nadie@ejemplo.com", password="password123"), 401, "incorrectos"))
c_clean = app.test_client()
me_bearer = c_clean.get("/api/auth/me", headers=auth_headers)
check("autenticación por Bearer header", me_bearer.status_code == 200 and me_bearer.get_json()["email"] == "ana@ejemplo.com")
check("Bearer header inválido -> 401", c_clean.get("/api/auth/me", headers={"Authorization": "Bearer token_falso"}).status_code == 401)
check("logout web", post("/api/auth/logout").status_code == 200)
check("tras logout, /api/auth/me -> 401", get("/api/auth/me").status_code == 401)

forgot = post("/api/auth/forgot-password", email="carlos1@ejemplo.com").get_json()
check("forgot-password no filtra token en respuesta", forgot["ok"] is True and "token" not in forgot)
with app.app_context():
    from backend.core.auth import create_reset_token
    carlos1 = User.query.filter_by(email="carlos1@ejemplo.com").first()
    reset_token = create_reset_token(carlos1.id)
check("reset contraseña corta -> 400", err(post("/api/auth/reset-password", token=reset_token, password="short"), 400, "8"))
check("reset contraseña válido", post("/api/auth/reset-password", token=reset_token, password="newsecret456").status_code == 200)
check("login con contraseña antigua falla", err(post("/api/auth/login", email="carlos1@ejemplo.com", password="password123"), 401, "incorrectos"))
c1_login = post("/api/auth/login", email="carlos1@ejemplo.com", password="newsecret456")
check("login con contraseña nueva funciona", c1_login.status_code == 200)
c1_headers = {"Authorization": f"Bearer {c1_login.get_json()['token']}"}
check("reset token inválido -> 400", err(post("/api/auth/reset-password", token="invalido", password="password123"), 400, "inválido"))
check("eliminar cuenta invalida su Bearer token",
      delete(f"/api/users/{c1_login.get_json()['user']['id']}").status_code == 200
      and c_clean.get("/api/auth/me", headers=c1_headers).status_code == 401)
# volver a iniciar sesión como Ana para el resto de pruebas
check("re-login Ana", post("/api/auth/login", email="ana@ejemplo.com", password="passwordAna123").status_code == 200)

# --- restaurantes: quien crea, es propietario ------------------------------------------------------------------
r = post("/api/users/1/restaurants", name="  La Paella  ", address="Calle Mayor 1", phone="600123123")
check("crear restaurante", r.status_code == 201 and r.get_json()["name"] == "La Paella", r.get_json())
rid = r.get_json()["id"]
check("zona horaria por defecto", r.get_json()["timezone"] == "Europe/Madrid")
with app.app_context():
    members = Membership.query.filter_by(restaurant_id=rid).all()
    check("el creador queda como propietario", len(members) == 1 and members[0].user_id == 1
          and db.session.get(Role, members[0].role_id).code == "owner" and members[0].ended_at is None
          and members[0].assigned_by_user_id == 1)
check("restaurante sin nombre", err(post("/api/users/1/restaurants", name=""), 400, "obligatorio"))
check("restaurante de un usuario inexistente", post("/api/users/999/restaurants", name="X").status_code == 404)
check("zona horaria inexistente", err(post("/api/users/1/restaurants", name="X", timezone="Marte/Olimpo"), 400, "zona horaria"))
canary = post("/api/users/1/restaurants", name="Canarias", timezone="Atlantic/Canary").get_json()
check("zona horaria válida", canary["timezone"] == "Atlantic/Canary")
other_owner = new_user("Otro propietario")
other_rest = new_restaurant(other_owner, "De otro")
mine = {x["id"] for x in get("/api/users/1/restaurants").get_json()}
check("cada usuario ve solo sus restaurantes", rid in mine and canary["id"] in mine and other_rest not in mine)
check("la app de clientes ve todos", {rid, canary["id"], other_rest} <= {x["id"] for x in get("/api/restaurants").get_json()})
r = patch(f"/api/restaurants/{rid}", name="La Paella Nueva", phone="", timezone="Europe/Lisbon")
check("editar restaurante", r.status_code == 200 and r.get_json()["name"] == "La Paella Nueva"
      and r.get_json()["phone"] is None and r.get_json()["timezone"] == "Europe/Lisbon", r.get_json())
check("editar con zona inválida", err(patch(f"/api/restaurants/{rid}", timezone="nada"), 400))
check("restaurante inexistente", get("/api/restaurants/999").status_code == 404)

# --- mesas ------------------------------------------------------------------------------------------------------
w = new_world()
R, T = w["restaurant"], w["table"]
r = post(f"/api/restaurants/{R}/tables", name="  Terraza 1 ", capacity="6")
check("crear mesa", r.status_code == 201 and r.get_json()["name"] == "Terraza 1" and r.get_json()["capacity"] == 6
      and r.get_json()["status"] == "libre", r.get_json())
check("mesa sin nombre", err(post(f"/api/restaurants/{R}/tables", name="", capacity=4), 400, "obligatorio"))
check("capacidad 0", err(post(f"/api/restaurants/{R}/tables", name="X", capacity=0), 400, "entre 1 y 50"))
check("capacidad no numérica", err(post(f"/api/restaurants/{R}/tables", name="X", capacity="muchas"), 400, "entero"))
check("mesa en restaurante inexistente", post("/api/restaurants/999/tables", name="X", capacity=2).status_code == 404)
detail = get(f"/api/tables/{T}").get_json()
check("detalle de mesa libre", detail["status"] == "libre" and detail["pending_bills"] == [] and detail["reservations"] == 0, detail)
r = patch(f"/api/tables/{T}", name="Mesa 9", capacity=8)
check("editar mesa", r.status_code == 200 and r.get_json()["name"] == "Mesa 9" and r.get_json()["capacity"] == 8)
check("mesa inexistente", get("/api/tables/999").status_code == 404)

# --- menú: archivar en vez de borrar -----------------------------------------------------------------------------
r = post(f"/api/restaurants/{R}/menu", name="Tortilla", price="12,50", description="De patata")
check("crear plato (precio con coma)", r.status_code == 201 and r.get_json()["price"] == 12.5 and r.get_json()["active"] is True)
tortilla = r.get_json()["id"]
check("precio negativo", err(post(f"/api/restaurants/{R}/menu", name="Mala", price=-1), 400, "entre 0 y 10000"))
check("precio no numérico", err(post(f"/api/restaurants/{R}/menu", name="Mala", price="mucho"), 400, "número"))
check("plato sin nombre", err(post(f"/api/restaurants/{R}/menu", name="", price=1), 400, "obligatorio"))
check("plato duplicado (otra capitalización)", err(post(f"/api/restaurants/{R}/menu", name="TORTILLA", price=1), 409, "Ya hay un plato"))
other_world_item = new_item(other_rest, "Tortilla", 9)
check("el mismo nombre en otro restaurante es válido", other_world_item > 0)
r = patch(f"/api/menu/{tortilla}", price=13, description="Con cebolla", active=False)
check("editar plato", r.status_code == 200 and r.get_json()["price"] == 13 and r.get_json()["active"] is False)
check("renombrar a un nombre ocupado", err(patch(f"/api/menu/{w['cana']}", name="tortilla"), 409, "Ya hay un plato"))
check("renombrar a su propio nombre", patch(f"/api/menu/{tortilla}", name="Tortilla").status_code == 200)
check("plato no disponible no se puede pedir", err(order(w, [(tortilla, 1)]), 409, "no está disponible"))
patch(f"/api/menu/{tortilla}", active=True)
check("vuelve a estar disponible", order(w, [(tortilla, 1)]).status_code == 201)
check("no se puede retirar con platos sin cobrar", err(delete(f"/api/menu/{tortilla}"), 409, "sin cobrar"))
# la comanda anterior se cancela y entonces sí se puede archivar
o = get(f"/api/tables/{T}/orders").get_json()[0]
post(f"/api/orders/{o['id']}/cancel")
r = delete(f"/api/menu/{tortilla}")
check("retirar plato = archivar", r.status_code == 200 and r.get_json() == {"deleted": True})
check("el plato archivado no se ve", get(f"/api/menu/{tortilla}").status_code == 404
      and tortilla not in {i["id"] for i in get(f"/api/restaurants/{R}/menu").get_json()})
check("sigue en la base de datos, con fecha", row(Item, tortilla).deleted_at is not None)
archived_list = get(f"/api/restaurants/{R}/menu?archived=1").get_json()
check("lista de archivados", [i["id"] for i in archived_list] == [tortilla] and archived_list[0]["archived"] is True)
check("un plato archivado no se puede pedir", err(order(w, [(tortilla, 1)]), 404, "ya no existe"))
new_tortilla = post(f"/api/restaurants/{R}/menu", name="Tortilla", price=11)
check("volver a ofrecer: plato nuevo con ID nuevo", new_tortilla.status_code == 201 and new_tortilla.get_json()["id"] != tortilla)
check("restaurar con otro activo del mismo nombre", err(post(f"/api/menu/{tortilla}/restore"), 409, "Ya hay un plato"))
delete(f"/api/menu/{new_tortilla.get_json()['id']}")
r = post(f"/api/menu/{tortilla}/restore")
check("restaurar el archivado (mismo ID)", r.status_code == 200 and r.get_json()["id"] == tortilla and r.get_json()["archived"] is False)
check("restaurar uno que no está archivado", post(f"/api/menu/{tortilla}/restore").status_code == 404)
with app.app_context():  # el índice único parcial protege aunque se salte la API
    db.session.add(Item(restaurant_id=R, name="Tortilla", price=1))
    try:
        db.session.commit()
        duplicated = True
    except IntegrityError:
        db.session.rollback()
        duplicated = False
check("la base de datos impide dos platos activos con el mismo nombre", not duplicated)

# --- métodos de pago -----------------------------------------------------------------------------------------------
check("método duplicado", err(post(f"/api/restaurants/{R}/payment-methods", name="EFECTIVO"), 409, "Ya existe"))
check("método sin nombre", err(post(f"/api/restaurants/{R}/payment-methods", name=""), 400, "obligatorio"))
card = new_method(R, "Tarjeta")
check("listar métodos", [m["name"] for m in get(f"/api/restaurants/{R}/payment-methods").get_json()] == ["Efectivo", "Tarjeta"])
check("archivar método", delete(f"/api/payment-methods/{card}").status_code == 200)
check("el archivado no se lista ni se encuentra", [m["name"] for m in get(f"/api/restaurants/{R}/payment-methods").get_json()] == ["Efectivo"]
      and delete(f"/api/payment-methods/{card}").status_code == 404)
check("se puede volver a crear con ese nombre", post(f"/api/restaurants/{R}/payment-methods", name="Tarjeta").status_code == 201)

# --- comandas -----------------------------------------------------------------------------------------------------
w = new_world()
R, T, CANA, PAELLA = w["restaurant"], w["table"], w["cana"], w["paella"]
r = order(w, [(CANA, 3), (PAELLA, 1, "sin marisco")], requests="Junto a la ventana")
o1 = r.get_json()
check("crear comanda", r.status_code == 201 and len(o1["lines"]) == 2 and o1["total"] == 21.5 and o1["status"] == "pedido", o1)
check("la línea guarda nombre, precio, estado y notas", o1["lines"][0]["name"] == "Caña" and o1["lines"][0]["unit_price"] == 2.5
      and o1["lines"][0]["status"] == "pedido" and o1["lines"][1]["notes"] == "sin marisco")
check("la comanda guarda quién y las notas", o1["user_id"] == w["user"] and o1["requests"] == "Junto a la ventana")
check("la mesa pasa a ocupada", table_status(w) == "ocupada")
t2 = new_table(R)
r = order(w, [(CANA, 1), (CANA, 2)], table=t2)
check("un plato repetido en la misma petición se suma", r.status_code == 201 and len(r.get_json()["lines"]) == 1
      and r.get_json()["lines"][0]["quantity"] == 3)
check("sin platos", err(order(w, []), 400, "al menos un plato"))
check("platos con formato no válido", err(post(f"/api/tables/{t2}/orders", user_id=w["user"], items="paella"), 400))
check("cantidad 0", err(order(w, [(CANA, 0)]), 400, "entre 1 y 99"))
check("cantidad 100", err(order(w, [(CANA, 100)]), 400, "entre 1 y 99"))
check("cantidad repetida que supera el máximo", err(order(w, [(CANA, 60), (CANA, 50)]), 400, "máxima"))
check("plato de otro restaurante", err(order(w, [(other_world_item, 1)]), 404, "ya no existe"))
check("comanda sin usuario", err(post(f"/api/tables/{T}/orders", items=[{"item_id": CANA, "quantity": 1}]), 400, "usuario"))
check("comanda de un usuario inexistente", err(post(f"/api/tables/{T}/orders", user_id=9999, items=[{"item_id": CANA, "quantity": 1}]), 404, "no existe"))
check("comanda en mesa inexistente", post("/api/tables/9999/orders", user_id=w["user"], items=[{"item_id": CANA, "quantity": 1}]).status_code == 404)

# cambio de precio: lo ya pedido no cambia; subir la cantidad crea línea nueva al precio actual
patch(f"/api/menu/{CANA}", price=3)
fresh = get(f"/api/orders/{o1['id']}").get_json()
check("cambiar el precio no toca lo ya pedido", fresh["lines"][0]["unit_price"] == 2.5 and fresh["total"] == 21.5)
r = patch(f"/api/orders/{o1['id']}", user_id=w["user"], add=[{"item_id": CANA, "quantity": 1}])
o1 = r.get_json()
check("añadir con el precio cambiado crea una línea nueva", r.status_code == 200 and len(o1["lines"]) == 3
      and o1["lines"][2]["unit_price"] == 3 and o1["lines"][0]["quantity"] == 3)
r = patch(f"/api/orders/{o1['id']}", user_id=w["user"], add=[{"item_id": CANA, "quantity": 1}])
o1 = r.get_json()
check("con el mismo precio y todavía 'pedido', se suma a esa línea", len(o1["lines"]) == 3 and o1["lines"][2]["quantity"] == 2)
check("el total mezcla precios", o1["total"] == 3 * 2.5 + 14 + 2 * 3, o1["total"])
check("añadir platos pide usuario", err(patch(f"/api/orders/{o1['id']}", add=[{"item_id": CANA, "quantity": 1}]), 400, "usuario"))

# estado por plato; el de la comanda se deduce del menos avanzado
L = line_ids(o1)  # caña 2,50 · paella · caña 3,00
r = patch(f"/api/order-items/{L[1]}", status="en_preparacion")
check("cambiar el estado de un plato", r.status_code == 200 and r.get_json()["lines"][1]["status"] == "en_preparacion")
check("la comanda sigue 'pedido' mientras haya platos sin empezar", r.get_json()["status"] == "pedido")
for lid in (L[0], L[2]):
    patch(f"/api/order-items/{lid}", status="listo_para_servir")
o = get(f"/api/orders/{o1['id']}").get_json()
check("estado deducido: el menos avanzado", o["status"] == "en_preparacion", o["status"])
check("el estado de la línea guarda cuándo cambió", row(OrderItem, L[1]).status_updated_at is not None)
r = patch(f"/api/orders/{o1['id']}", user_id=w["user"], add=[{"item_id": PAELLA, "quantity": 1}])
check("si la paella ya está en preparación, otra paella es línea nueva", len(r.get_json()["lines"]) == 4)
L = line_ids(r.get_json())
check("estado no válido", err(patch(f"/api/order-items/{L[0]}", status="volando"), 400, "no es válido"))
for lid in L:
    patch(f"/api/order-items/{lid}", status="servido")
check("todo servido -> comanda servida", get(f"/api/orders/{o1['id']}").get_json()["status"] == "servido")
check("servir no libera la mesa (falta cobrar)", table_status(w) == "ocupada")

# cantidades, notas y cancelaciones por plato
o = get(f"/api/orders/{o1['id']}").get_json()
L = line_ids(o)
r = patch(f"/api/order-items/{L[0]}", quantity=2)
check("bajar la cantidad de un plato", r.status_code == 200 and r.get_json()["lines"][0]["quantity"] == 2 and r.get_json()["total"] == o["total"] - 2.5)
check("subir la cantidad no se permite (se añade el plato)", err(patch(f"/api/order-items/{L[0]}", quantity=5), 400, "añade el plato"))
check("notas de un plato", patch(f"/api/order-items/{L[0]}", notes="poco fría").get_json()["lines"][0]["notes"] == "poco fría")
r = patch(f"/api/order-items/{L[2]}", quantity=0)
check("cantidad 0 = cancelar el plato", r.status_code == 200 and r.get_json()["lines"][2]["status"] == "cancelado"
      and r.get_json()["total"] == 2 * 2.5 + 14 + 14, r.get_json()["total"])
check("un plato cancelado no se puede cambiar", err(patch(f"/api/order-items/{L[2]}", status="pedido"), 409, "cancelado"))
check("plato inexistente", patch("/api/order-items/99999", status="servido").status_code == 404)
check("los platos cancelados no cuentan en lo pendiente", [x for x in get(f"/api/tables/{T}/orders").get_json()[0]["lines"] if x["status"] == "cancelado"][0]["unbilled_quantity"] == 0)

# todo o nada, y platos de otra comanda
other_order = order(w, [(CANA, 1)], table=t2).get_json()
before = get(f"/api/orders/{o1['id']}").get_json()
r = patch(f"/api/orders/{o1['id']}", user_id=w["user"], lines=[{"id": L[0], "quantity": 1}], add=[{"item_id": 99999, "quantity": 1}])
check("una modificación con error no aplica nada", r.status_code == 404 and get(f"/api/orders/{o1['id']}").get_json() == before)
check("plato de otra comanda", err(patch(f"/api/orders/{o1['id']}", lines=[{"id": line_ids(other_order)[0], "quantity": 1}]), 404, "no es de esta comanda"))
check("notas de la comanda", patch(f"/api/orders/{o1['id']}", requests="Sin prisa").get_json()["requests"] == "Sin prisa")

# cancelar una comanda entera: no se borra
cancelled = post(f"/api/orders/{other_order['id']}/cancel").get_json()
check("cancelar comanda", cancelled["status"] == "cancelada" and cancelled["total"] == 0
      and all(x["status"] == "cancelado" for x in cancelled["lines"]))
check("la comanda cancelada sigue en la base de datos", row(Order, other_order["id"]) is not None and count(OrderItem, OrderItem.order_id == other_order["id"]) == 1)
check("otra comanda sin cancelar mantiene la mesa ocupada", table_status(w, t2) == "ocupada")
check("cancelar dos veces", err(post(f"/api/orders/{other_order['id']}/cancel"), 409, "ya estaba cancelada"))
check("cambiar una comanda cancelada", err(patch(f"/api/orders/{other_order['id']}", requests="x"), 409, "cancelada"))
check("comanda inexistente", get("/api/orders/99999").status_code == 404 and post("/api/orders/99999/cancel").status_code == 404)

# --- facturas: cobro plato a plato -----------------------------------------------------------------------------
w = new_world()
R, T, CANA, PAELLA, M = w["restaurant"], w["table"], w["cana"], w["paella"], w["method"]
table_name = get(f"/api/tables/{T}").get_json()["name"]
o = order(w, [(CANA, 4), (PAELLA, 2)]).get_json()
LC, LP = line_ids(o)


def bill(table=None, items=None):
    payload = {"user_id": w["user"]}
    if items is not None:
        payload["items"] = [{"order_item_id": i, "quantity": q} for i, q in items]
    return post(f"/api/tables/{table or T}/bills", **payload)


def pending_ids():
    return [b["id"] for b in get(f"/api/tables/{T}").get_json()["pending_bills"]]


r = bill(items=[(LC, 3)])
A = r.get_json()
check("factura de una parte: 3 cañas", r.status_code == 201 and A["status"] == "pendiente" and A["total"] == 7.5
      and A["lines"] == [{"name": "Caña", "unit_price": 2.5, "quantity": 3, "subtotal": 7.5}], A)
check("la factura guarda el nombre de la mesa", A["table"] == table_name and A["user_id"] == w["user"])
check("pedir más de lo que queda por facturar", err(bill(items=[(LC, 2)]), 409, "solo quedan 1"))
check("plato inexistente o de otra mesa", err(bill(items=[(99999, 1)]), 409, "no se puede facturar"))
check("sin platos elegidos", err(bill(items=[]), 400, "Elige"))
check("formato de platos no válido", err(post(f"/api/tables/{T}/bills", user_id=w["user"], items=["caña"]), 400))
check("cantidad 0 en la factura", err(bill(items=[(LC, 0)]), 400, "entre 1 y 99"))
check("facturar sin usuario", err(post(f"/api/tables/{T}/bills", items=[{"order_item_id": LC, "quantity": 1}]), 400, "usuario"))
B = bill(items=[(LP, 1), (LC, 1)]).get_json()
check("segunda factura: una línea de comanda se reparte entre facturas", B["total"] == 16.5 and len(B["lines"]) == 2, B)
o = get(f"/api/orders/{o['id']}").get_json()
check("cada plato muestra cuánto está facturado y cuánto falta",
      (o["lines"][0]["billed_quantity"], o["lines"][0]["unbilled_quantity"], o["lines"][1]["billed_quantity"],
       o["lines"][1]["unbilled_quantity"]) == (4, 0, 1, 1), o["lines"])
C = bill().get_json()
check("sin elegir platos se factura todo lo que falta", C["total"] == 14 and C["lines"][0]["name"] == "Paella", C)
check("ya no queda nada por facturar", err(bill(), 409, "nada que facturar"))
check("la mesa tiene tres facturas pendientes", pending_ids() == [A["id"], B["id"], C["id"]])
check("no se puede cancelar un plato que está en una factura", err(patch(f"/api/order-items/{LC}", status="cancelado"), 409, "ya está en una factura"))
check("ni bajar su cantidad de lo facturado", err(patch(f"/api/order-items/{LC}", quantity=3), 409, "ya hay 4 en facturas"))
check("ni cancelar la comanda", err(post(f"/api/orders/{o['id']}/cancel"), 409, "factura"))
r = order(w, [(CANA, 1)])
check("se pueden añadir comandas aunque haya facturas pendientes", r.status_code == 201)
check("y esa comanda, no facturada, se cancela sin problema", post(f"/api/orders/{r.get_json()['id']}/cancel").status_code == 200)

r = post(f"/api/bills/{A['id']}/void", user_id=w["user"])
check("anular una factura pendiente", r.status_code == 200 and r.get_json()["status"] == "anulada" and r.get_json()["voided_at"]
      and r.get_json()["lines"][0]["quantity"] == 3, r.get_json())
check("la anulada conserva su contenido en la base de datos", count(BillItem, BillItem.bill_id == A["id"]) == 1 and row(Bill, A["id"]) is not None)
check("queda anotado quién la anuló", row(Bill, A["id"]).voided_by_user_id == w["user"])
check("sus platos vuelven a estar sin facturar", get(f"/api/orders/{o['id']}").get_json()["lines"][0]["unbilled_quantity"] == 3)
check("la anulada ya no está pendiente", pending_ids() == [B["id"], C["id"]])
check("anular otra vez", err(post(f"/api/bills/{A['id']}/void", user_id=w["user"]), 409, "ya está anulada"))
check("cobrar una anulada", err(post(f"/api/bills/{A['id']}/pay", payment_method_id=M), 409, "anulada"))
check("anular exige usuario", err(post(f"/api/bills/{B['id']}/void"), 400, "usuario"))

other = new_world()
check("cobrar con el método de otro restaurante", err(post(f"/api/bills/{B['id']}/pay", payment_method_id=other["method"]), 404, "no existe en este restaurante"))
check("cobrar sin método", err(post(f"/api/bills/{B['id']}/pay"), 400, "método"))
archived_method = new_method(R, "Bizum")
delete(f"/api/payment-methods/{archived_method}")
check("cobrar con un método archivado", err(post(f"/api/bills/{B['id']}/pay", payment_method_id=archived_method), 404))
r = post(f"/api/bills/{B['id']}/pay", payment_method_id=M)
check("cobrar", r.status_code == 200 and r.get_json()["status"] == "pagada" and r.get_json()["payment_method"] == "Efectivo"
      and r.get_json()["close_datetime"], r.get_json())
check("cobrar dos veces", err(post(f"/api/bills/{B['id']}/pay", payment_method_id=M), 409, "ya está cobrada"))
check("anular una cobrada", err(post(f"/api/bills/{B['id']}/void", user_id=w["user"]), 409, "cobrada"))
o = get(f"/api/orders/{o['id']}").get_json()
check("cada plato muestra lo cobrado", (o["lines"][0]["paid_quantity"], o["lines"][1]["paid_quantity"]) == (1, 1), o["lines"])
post(f"/api/bills/{C['id']}/pay", payment_method_id=M)
check("mesa ocupada mientras queden platos sin cobrar", table_status(w) == "ocupada")
D = bill().get_json()
check("se factura lo que quedó libre tras anular", D["total"] == 7.5 and D["lines"][0]["quantity"] == 3)
check("con una factura pendiente la mesa sigue ocupada", table_status(w) == "ocupada" and pending_ids() == [D["id"]])
post(f"/api/bills/{D['id']}/pay", payment_method_id=M)
check("todo cobrado: mesa libre", table_status(w) == "libre" and get(f"/api/tables/{T}/orders").get_json() == [])
history = get(f"/api/restaurants/{R}/bills").get_json()
check("historial: de la última a la primera", [h["id"] for h in history] == sorted([A["id"], B["id"], C["id"], D["id"]], reverse=True))
check("historial: estados", Counter(h["status"] for h in history) == {"pagada": 3, "anulada": 1})
check("lo cobrado suma 16,50 + 14 + 7,50", sum(h["total"] for h in history if h["status"] == "pagada") == 38.0)
patch(f"/api/menu/{CANA}", price=4, name="Caña grande")
check("cambiar el menú no cambia una factura ya hecha", get(f"/api/bills/{B['id']}").get_json()["lines"] ==
      [{"name": "Paella", "unit_price": 14.0, "quantity": 1, "subtotal": 14.0}, {"name": "Caña", "unit_price": 2.5, "quantity": 1, "subtotal": 2.5}])
patch(f"/api/tables/{T}", name="Mesa renombrada")
check("ni renombrar la mesa", get(f"/api/bills/{B['id']}").get_json()["table"] == table_name)
check("factura inexistente", get("/api/bills/99999").status_code == 404 and post("/api/bills/99999/pay", payment_method_id=M).status_code == 404)
t3 = new_table(R)
oo = order(w, [(PAELLA, 1)], table=t3).get_json()
post(f"/api/orders/{oo['id']}/cancel")
check("una mesa con todo cancelado está libre", table_status(w, t3) == "libre")
check("con todo cobrado, ya se puede retirar el plato", delete(f"/api/menu/{CANA}").status_code == 200)

# --- reservas ---------------------------------------------------------------------------------------------------
w = new_world()
R, T = w["restaurant"], w["table"]
T2 = new_table(R, "Mesa 2")
luis, marta = new_customer("Luis"), new_customer("Marta")


def reserve(customer, table, date=FUTURE, time="21:00"):
    return post("/api/reservations", customer_id=customer, table_id=table, date=date, time=time)


r = reserve(luis, T)
res = r.get_json()
check("reservar", r.status_code == 201 and res["status"] == "confirmada" and res["customer"] == "Luis" and res["date"] == FUTURE
      and res["time"] == "21:00" and res["restaurant_id"] == R and res["table_id"] == T, res)
check("misma mesa y hora: ocupada", err(reserve(marta, T), 409, "ya está reservada"))
check("misma mesa, otra hora", reserve(marta, T, time="22:00").status_code == 201)
check("otra mesa, misma hora", reserve(marta, T2).status_code == 201)
check("fecha no válida", err(reserve(luis, T, date="2099-13-01"), 400, "fecha"))
check("hora no válida", err(reserve(luis, T, time="25:00"), 400, "hora"))
check("cliente inexistente", reserve(9999, T).status_code == 404)
check("mesa inexistente", reserve(luis, 9999).status_code == 404)
flags = {t["id"]: t["reserved"] for t in get(f"/api/restaurants/{R}/tables?date={FUTURE}&time=21:00").get_json()}
check("las mesas indican si están reservadas en una franja", flags == {T: True, T2: True}, flags)
flags = {t["id"]: t["reserved"] for t in get(f"/api/restaurants/{R}/tables?date={FUTURE}&time=22:00").get_json()}
check("...y solo en esa franja", flags == {T: True, T2: False}, flags)
flags = {t["id"]: t["reserved"] for t in get(f"/api/restaurants/{R}/tables?date={FUTURE}&time=21:00&exclude_reservation={res['id']}").get_json()}
check("excluyendo la reserva que se edita", flags == {T: False, T2: True}, flags)
check("cambiar la hora", patch(f"/api/reservations/{res['id']}", time="20:00").get_json()["time"] == "20:00")
check("cambiar a una franja ocupada", err(patch(f"/api/reservations/{res['id']}", time="22:00"), 409, "ya está reservada"))
check("cambiar de mesa", patch(f"/api/reservations/{res['id']}", table_id=T2, time="19:00").get_json()["table_id"] == T2)
other_world = new_world()
check("cambiar a una mesa de otro restaurante", err(patch(f"/api/reservations/{res['id']}", table_id=other_world["table"]), 404, "no existe en este restaurante"))
check("cambiar la fecha", patch(f"/api/reservations/{res['id']}", date="2099-05-02").get_json()["date"] == "2099-05-02")
r = post(f"/api/reservations/{res['id']}/cancel")
check("cancelar una reserva", r.status_code == 200 and r.get_json()["status"] == "cancelada")
check("queda en la base de datos con fecha de cancelación", row(Reservation, res["id"]).cancelled_at is not None)
check("cancelar dos veces", err(post(f"/api/reservations/{res['id']}/cancel"), 409, "ya estaba cancelada"))
check("cambiar una reserva cancelada", err(patch(f"/api/reservations/{res['id']}", time="18:00"), 409, "cancelada"))
check("la reserva cancelada se puede consultar", get(f"/api/reservations/{res['id']}").get_json()["status"] == "cancelada")
check("la franja cancelada se puede volver a reservar", reserve(marta, T2, date="2099-05-02", time="19:00").status_code == 201)
listing = get(f"/api/customers/{marta}/reservations").get_json()
check("reservas confirmadas de un cliente, en orden", [(x["date"], x["time"], x["table_id"]) for x in listing] ==
      [(FUTURE, "21:00", T2), (FUTURE, "22:00", T), ("2099-05-02", "19:00", T2)], listing)
check("...desde una fecha", len(get(f"/api/customers/{marta}/reservations?from=2099-05-02").get_json()) == 1)
check("el cliente cancelado no aparece en la lista", res["id"] not in {x["id"] for x in get(f"/api/customers/{luis}/reservations").get_json()})
day = get(f"/api/restaurants/{R}/reservations?date={FUTURE}").get_json()
check("reservas del restaurante en un día", [(x["time"], x["table_id"]) for x in day] == [("21:00", T2), ("22:00", T)], day)
check("...a una hora", len(get(f"/api/restaurants/{R}/reservations?date={FUTURE}&time=22:00").get_json()) == 1)
check("reservas del restaurante sin fecha", err(get(f"/api/restaurants/{R}/reservations"), 400, "fecha"))
check("reserva inexistente", get("/api/reservations/99999").status_code == 404)
with app.app_context():
    now = datetime.now(timezone.utc)
    kiritimati, pago_pago = Restaurant(name="K", timezone="Pacific/Kiritimati"), Restaurant(name="P", timezone="Pacific/Pago_Pago")
    ahora = datetime.now(timezone.utc)
    check("«hoy» depende de la zona horaria del restaurante",
          local_now(kiritimati)[0] in {(now + timedelta(hours=14)).date(), (ahora + timedelta(hours=14)).date()}
          and local_now(pago_pago)[0] in {(now - timedelta(hours=11)).date(), (ahora - timedelta(hours=11)).date()})

# --- archivar una mesa, un restaurante o un plato: nada se borra ------------------------------------------------
w = new_world()
R, T, CANA = w["restaurant"], w["table"], w["cana"]
luis = new_customer("Luis")
res_future = reserve(luis, T).get_json()["id"]
res_past = reserve(luis, T, date=PAST).get_json()["id"]
check("solo cuentan las reservas futuras de la mesa", get(f"/api/tables/{T}").get_json()["reservations"] == 1)
o = order(w, [(CANA, 1)]).get_json()
check("no se puede eliminar una mesa ocupada", err(delete(f"/api/tables/{T}"), 409, "ocupada"))
b = post(f"/api/tables/{T}/bills", user_id=w["user"]).get_json()
check("ni con una factura pendiente", err(delete(f"/api/tables/{T}"), 409, "ocupada"))
post(f"/api/bills/{b['id']}/pay", payment_method_id=w["method"])
r = delete(f"/api/tables/{T}")
check("eliminar una mesa libre = archivarla", r.status_code == 200 and row(RestaurantTable, T).deleted_at is not None)
check("la mesa archivada no se ve", get(f"/api/tables/{T}").status_code == 404
      and T not in {t["id"] for t in get(f"/api/restaurants/{R}/tables").get_json()})
check("su reserva futura se cancela", row(Reservation, res_future).status == "cancelada" and row(Reservation, res_future).cancelled_at is not None)
check("su reserva pasada se conserva", row(Reservation, res_past).status == "confirmada")
check("la factura y la comanda antiguas se conservan", get(f"/api/bills/{b['id']}").status_code == 200 and row(Order, o["id"]) is not None)
check("no se puede reservar ni comandar en una mesa archivada", reserve(luis, T, date="2099-06-01").status_code == 404
      and order(w, [(CANA, 1)]).status_code == 404)
check("la lista del cliente no muestra mesas archivadas", get(f"/api/customers/{luis}/reservations").get_json() == [])
check("archivar dos veces", delete(f"/api/tables/{T}").status_code == 404)

w = new_world()
R, T, CANA = w["restaurant"], w["table"], w["cana"]
T2 = new_table(R)
res = reserve(luis, T2).get_json()["id"]
o = order(w, [(CANA, 1)]).get_json()
check("no se puede eliminar un restaurante con mesas ocupadas", err(delete(f"/api/restaurants/{R}"), 409, "ocupadas"))
b = post(f"/api/tables/{T}/bills", user_id=w["user"]).get_json()
post(f"/api/bills/{b['id']}/pay", payment_method_id=w["method"])
r = delete(f"/api/restaurants/{R}")
check("eliminar un restaurante = archivarlo", r.status_code == 200 and row(Restaurant, R).deleted_at is not None)
for path in (f"/api/restaurants/{R}", f"/api/restaurants/{R}/tables", f"/api/restaurants/{R}/menu", f"/api/restaurants/{R}/bills",
             f"/api/restaurants/{R}/payment-methods", f"/api/restaurants/{R}/reservations?date={FUTURE}", f"/api/tables/{T}",
             f"/api/menu/{CANA}", f"/api/bills/{b['id']}", f"/api/orders/{o['id']}"):
    check(f"restaurante archivado: GET {path} -> 404", get(path).status_code == 404)
check("no sale en las listas", R not in {x["id"] for x in get("/api/restaurants").get_json()}
      and R not in {x["id"] for x in get(f"/api/users/{w['user']}/restaurants").get_json()})
check("sus reservas futuras se cancelan", row(Reservation, res).status == "cancelada")
check("la lista del cliente no muestra restaurantes archivados", get(f"/api/customers/{luis}/reservations").get_json() == [])
check("las filas siguen en la base de datos", all(row(m, i) is not None for m, i in
      ((Item, CANA), (RestaurantTable, T), (Order, o["id"]), (Bill, b["id"]), (PaymentMethod, w["method"]))))
check("no se puede crear nada dentro", post(f"/api/restaurants/{R}/tables", name="X", capacity=2).status_code == 404
      and post(f"/api/restaurants/{R}/menu", name="X", price=1).status_code == 404
      and order(w, [(CANA, 1)]).status_code == 404 and delete(f"/api/restaurants/{R}").status_code == 404)

# --- clientes y cuentas: se anonimizan, no se borran -----------------------------------------------------------
w = new_world()
luis = new_customer("Luis")
res_future, res_past = reserve(luis, w["table"]).get_json()["id"], reserve(luis, w["table"], date=PAST).get_json()["id"]
check("eliminar un cliente", delete(f"/api/customers/{luis}").status_code == 200)
cust = row(Customer, luis)
check("el cliente queda anonimizado en la base de datos", cust.name == "Cliente eliminado" and cust.deleted_at is not None)
check("sus reservas futuras se cancelan; las pasadas se conservan", row(Reservation, res_future).status == "cancelada"
      and row(Reservation, res_past).status == "confirmada")
check("ya no existe para la app", get(f"/api/customers/{luis}").status_code == 404 and delete(f"/api/customers/{luis}").status_code == 404
      and luis not in {x["id"] for x in get("/api/customers").get_json()})
check("no puede reservar", reserve(luis, w["table"], date="2099-07-01").status_code == 404)
check("cliente inexistente en el listado de reservas", get(f"/api/customers/{luis}/reservations").status_code == 404)

w = new_world()
uid, R = w["user"], w["restaurant"]
restaurant_name = get(f"/api/restaurants/{R}").get_json()["name"]
r = delete(f"/api/users/{uid}")
check("el único propietario no puede eliminar su cuenta", err(r, 409, "único propietario") and restaurant_name in r.get_json()["error"], r.get_json())
second = new_user("Segundo", "segundo@ejemplo.com")
with app.app_context():
    add_member(db.session.get(User, second), db.session.get(Restaurant, R), "owner", assigned_by=db.session.get(User, uid))
    db.session.commit()
o = order(w, [(w["cana"], 1)]).get_json()
check("con otro propietario sí puede", delete(f"/api/users/{uid}").status_code == 200)
with app.app_context():
    gone = db.session.get(User, uid)
    check("la cuenta queda anonimizada", gone.username == "Usuario eliminado" and gone.email is None and gone.hashed_password is None
          and gone.is_active is False and gone.deleted_at is not None)
    check("su pertenencia termina", all(m.ended_at is not None for m in Membership.query.filter_by(user_id=uid)))
check("ya no existe para la app", get(f"/api/users/{uid}").status_code == 404 and uid not in {u["id"] for u in get("/api/users").get_json()})
check("sus comandas conservan el autor", row(Order, o["id"]).user_id == uid)
check("el restaurante sigue y lo ve el otro propietario", R in {x["id"] for x in get(f"/api/users/{second}/restaurants").get_json()})
check("el usuario eliminado no puede crear nada", post(f"/api/users/{uid}/restaurants", name="X").status_code == 404
      and order(w, [(w["cana"], 1)]).status_code == 404)
check("no se puede eliminar dos veces", delete(f"/api/users/{uid}").status_code == 404)
w = new_world()
delete(f"/api/restaurants/{w['restaurant']}")
check("con el restaurante archivado ya no bloquea", delete(f"/api/users/{w['user']}").status_code == 200)
alone = new_user("Sin restaurantes", "sola@ejemplo.com")
check("una cuenta sin restaurantes se elimina sin más", delete(f"/api/users/{alone}").status_code == 200)
again = post("/api/users", username="Vuelve", email="sola@ejemplo.com", password="password123")
check("volver a registrar el mismo email crea una cuenta nueva con ID nuevo", again.status_code == 201 and again.get_json()["id"] != alone)
linked = new_user("Con perfil", "perfil@ejemplo.com")
with app.app_context():
    profile = Customer(name="Perfil", user_id=linked)
    db.session.add(profile)
    db.session.commit()
    profile_id = profile.id
    db.session.add(Customer(name="Segundo perfil", user_id=linked))
    try:
        db.session.commit()
        two_profiles = True
    except IntegrityError:
        db.session.rollback()
        two_profiles = False
check("una cuenta solo puede tener un perfil de cliente activo", not two_profiles)
delete(f"/api/users/{linked}")
check("al eliminar la cuenta se anonimiza su perfil de cliente", row(Customer, profile_id).name == "Cliente eliminado")

# --- pertenencias: una activa por persona y restaurante ---------------------------------------------------------
w = new_world()
staff = new_user("Camarero")
with app.app_context():
    boss, person, place = db.session.get(User, w["user"]), db.session.get(User, staff), db.session.get(Restaurant, w["restaurant"])
    add_member(person, place, "waiter", assigned_by=boss)
    db.session.commit()
    add_member(person, place, "cook")
    try:
        db.session.commit()
        twice = True
    except IntegrityError:
        db.session.rollback()
        twice = False
    check("no puede tener dos roles a la vez en el mismo restaurante", not twice)
    current = Membership.query.filter_by(user_id=staff, restaurant_id=w["restaurant"], ended_at=None).one()
    current.ended_at = datetime.now(timezone.utc)
    db.session.commit()
    add_member(person, place, "manager", assigned_by=boss)
    db.session.commit()
    check("quien se va y vuelve tiene una fila nueva", Membership.query.filter_by(user_id=staff, restaurant_id=w["restaurant"]).count() == 2)

# --- invariantes sobre todos los datos que han ido quedando ------------------------------------------------------
with app.app_context():
    billed = Counter()
    for item, owner in db.session.query(BillItem, Bill).join(Bill, Bill.id == BillItem.bill_id):
        if owner.voided_at is None and item.order_item_id is not None:
            billed[item.order_item_id] += item.quantity
    over = [(lid, qty) for lid, qty in billed.items() if qty > db.session.get(OrderItem, lid).quantity]
    check("nunca se factura más de lo pedido", not over, over)
    wrong = []
    for owner in Bill.query:
        total = sum(i.quantity * i.unit_price for i in BillItem.query.filter_by(bill_id=owner.id))
        if abs(total - owner.total) > 0.005:
            wrong.append((owner.id, total, owner.total))
    check("el total de cada factura es la suma de sus líneas", not wrong, wrong)
    check("ninguna factura está cobrada y anulada a la vez", not Bill.query.filter(Bill.close_datetime.isnot(None), Bill.voided_at.isnot(None)).count())
    check("ninguna línea con cantidad no válida", not OrderItem.query.filter(OrderItem.quantity < 1).count())
    stale = (Reservation.query.join(RestaurantTable, RestaurantTable.id == Reservation.table_id)
             .filter(Reservation.status == "confirmada", Reservation.date >= datetime.now(timezone.utc).date() + timedelta(days=2),
                     RestaurantTable.deleted_at.isnot(None)).count())
    check("ninguna reserva futura confirmada en mesas archivadas", stale == 0)

# --- simultaneidad (solo con PostgreSQL) -----------------------------------------------------------------------
if kind != "sqlite":
    def run_together(jobs):
        gate, outcomes = threading.Barrier(len(jobs)), []

        def worker(job):
            client = app.test_client()
            gate.wait()
            outcomes.append(job(client).status_code)

        threads = [threading.Thread(target=worker, args=(job,)) for job in jobs]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        return Counter(outcomes)

    w = new_world()
    people = [new_customer() for _ in range(20)]
    outcome = run_together([lambda cl, p=p: cl.post("/api/reservations", json={"customer_id": p, "table_id": w["table"], "date": FUTURE, "time": "21:00"}) for p in people])
    check("20 reservas simultáneas de la misma mesa: solo una", outcome == {201: 1, 409: 19}, outcome)

    w = new_world()
    order(w, [(w["cana"], 3)])
    outcome = run_together([lambda cl: cl.post(f"/api/tables/{w['table']}/bills", json={"user_id": w["user"]}, headers=auth_headers) for _ in range(8)])
    check("8 facturas simultáneas de los mismos platos: solo una", outcome == {201: 1, 409: 7}, outcome)
    with app.app_context():
        total_billed = sum(i.quantity for i in BillItem.query.join(Bill, Bill.id == BillItem.bill_id).filter(Bill.table_id == w["table"], Bill.voided_at.is_(None)))
    check("...y lo facturado es exactamente lo pedido", total_billed == 3, total_billed)

    for _ in range(5):
        w = new_world()
        order(w, [(w["cana"], 1)])
        b = post(f"/api/tables/{w['table']}/bills", user_id=w["user"]).get_json()["id"]
        outcome = run_together([
            lambda cl: cl.post(f"/api/bills/{b}/pay", json={"payment_method_id": w["method"]}, headers=auth_headers),
            lambda cl: cl.post(f"/api/bills/{b}/void", json={"user_id": w["user"]}, headers=auth_headers),
        ])
        final = row(Bill, b)
        check("cobrar y anular a la vez: solo una de las dos", outcome == {200: 1, 409: 1}
              and (final.close_datetime is None) != (final.voided_at is None), (outcome, final.close_datetime, final.voided_at))

print(f"OK: {passed} comprobaciones")
