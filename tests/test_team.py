"""Pruebas de permisos y equipo: qué puede hacer cada rol (matriz completa), la regla de no escalada, el último
propietario, las invitaciones (por id y por enlace, caducidad, revocación) y lo que ve el cocinero.

Desde la raíz del repositorio:
    python tests/test_team.py
    TEST_DATABASE_URL=postgresql://usuario:clave@host/base_vacia python tests/test_team.py postgres
"""
from datetime import timedelta

from support import *  # noqa: F401,F403
from support import STATE, finish
from backend.core.utils import utcnow

print(f"== Equipo y permisos sobre {kind}")

w = new_world()
R, T, CANA, PAELLA = w["restaurant"], w["table"], w["cana"], w["paella"]
owner = w["user"]
manager = staff(w, "manager", "Marta")
waiter = staff(w, "waiter", "Willy")
waiter2 = staff(w, "waiter", "Wanda")
cook = staff(w, "cook", "Carlos")
outsider = new_user("Ajeno")
ROLES = {"owner": owner, "manager": manager, "waiter": waiter, "cook": cook, "outsider": outsider}

# --- quién soy yo en este restaurante ----------------------------------------------------------------------------
me = {name: get(f"/api/restaurants/{R}/me", as_=uid) for name, uid in ROLES.items() if name != "outsider"}
check("sin decir quién eres: 401", err(get(f"/api/restaurants/{R}/me", as_=NOBODY), 401, "Indica qué usuario"))
check("quien no trabaja aquí: 403", err(get(f"/api/restaurants/{R}/me", as_=outsider), 403, "No trabajas"))
check("el propietario lo tiene todo", me["owner"].get_json()["all_privileges"] and len(me["owner"].get_json()["privileges"]) == 16)
check("el encargado: todo menos gestionar el restaurante",
      len(me["manager"].get_json()["privileges"]) == 15 and "restaurant.manage" not in me["manager"].get_json()["privileges"]
      and "team.manage" in me["manager"].get_json()["privileges"])
check("el camarero", set(me["waiter"].get_json()["privileges"]) == {"orders.view", "orders.create", "orders.edit_own", "orders.set_status", "bills.issue", "bills.pay"})
check("el cocinero: solo cocina", me["cook"].get_json()["kitchen_only"] is True and set(me["cook"].get_json()["privileges"]) == {"orders.view", "orders.set_status", "bills.issue"}
      and not me["waiter"].get_json()["kitchen_only"])
check("el rol aparece con su nombre", me["manager"].get_json()["role"] == {"id": role_id("manager"), "code": "manager", "name": "Encargado"})

# --- matriz: qué puede hacer cada rol ----------------------------------------------------------------------------
def fresh_order(by=None):
    return order(w, [(CANA, 2), (PAELLA, 1)], as_=by or owner).get_json()


def first_line(o):
    return line_ids(o)[0]


def pending_bill():
    fresh_order()
    return post(f"/api/tables/{T}/bills", as_=owner).get_json()["id"]


ACTIONS = [
    ("ver las comandas de la mesa", lambda who: get(f"/api/tables/{T}/orders", as_=who), {"owner", "manager", "waiter", "cook"}),
    ("ver el detalle de la mesa", lambda who: get(f"/api/tables/{T}", as_=who), {"owner", "manager", "waiter", "cook"}),
    ("ver los métodos de pago", lambda who: get(f"/api/restaurants/{R}/payment-methods", as_=who), {"owner", "manager", "waiter", "cook"}),
    ("crear una comanda", lambda who: order(w, [(CANA, 1)], as_=who), {"owner", "manager", "waiter"}),
    ("añadir platos a una comanda de otro", lambda who: patch(f"/api/orders/{fresh_order()['id']}", as_=who, add=[{"item_id": CANA, "quantity": 1}]), {"owner", "manager"}),
    ("cambiar las notas de una comanda de otro", lambda who: patch(f"/api/orders/{fresh_order()['id']}", as_=who, requests="Sin prisa"), {"owner", "manager"}),
    ("bajar la cantidad de un plato de otro", lambda who: patch(f"/api/order-items/{first_line(fresh_order())}", as_=who, quantity=1), {"owner", "manager"}),
    ("quitar un plato (cantidad 0)", lambda who: patch(f"/api/order-items/{first_line(fresh_order())}", as_=who, quantity=0), {"owner", "manager"}),
    ("cancelar un plato con el estado", lambda who: patch(f"/api/order-items/{first_line(fresh_order())}", as_=who, status="cancelado"), {"owner", "manager"}),
    ("cancelar una comanda", lambda who: post(f"/api/orders/{fresh_order()['id']}/cancel", as_=who), {"owner", "manager"}),
    ("cambiar el estado de un plato", lambda who: patch(f"/api/order-items/{first_line(fresh_order())}", as_=who, status="en_preparacion"), {"owner", "manager", "waiter", "cook"}),
    ("emitir una factura", lambda who: (fresh_order(), post(f"/api/tables/{T}/bills", as_=who))[1], {"owner", "manager", "waiter", "cook"}),
    ("cobrar una factura", lambda who: post(f"/api/bills/{pending_bill()}/pay", as_=who, payment_method_id=w["method"]), {"owner", "manager", "waiter"}),
    ("anular una factura", lambda who: post(f"/api/bills/{pending_bill()}/void", as_=who), {"owner", "manager"}),
    ("ver una factura", lambda who: get(f"/api/bills/{pending_bill()}", as_=who), {"owner", "manager", "waiter", "cook"}),
    ("ver el historial de facturas", lambda who: get(f"/api/restaurants/{R}/bills", as_=who), {"owner", "manager"}),
    ("crear un método de pago", lambda who: post(f"/api/restaurants/{R}/payment-methods", as_=who, name=unique("Pago")), {"owner", "manager"}),
    ("crear un plato", lambda who: post(f"/api/restaurants/{R}/menu", as_=who, name=unique("Plato"), price=1), {"owner", "manager"}),
    ("ver los platos retirados", lambda who: get(f"/api/restaurants/{R}/menu?archived=1", as_=who), {"owner", "manager"}),
    ("crear una categoría", lambda who: post(f"/api/restaurants/{R}/categories", as_=who, name=unique("Cat")), {"owner", "manager"}),
    ("crear una mesa", lambda who: post(f"/api/restaurants/{R}/tables", as_=who, name=unique("Mesa"), capacity=2), {"owner", "manager"}),
    ("crear una zona", lambda who: post(f"/api/restaurants/{R}/facilities", as_=who, name=unique("Zona")), {"owner", "manager"}),
    ("ver las reservas del día", lambda who: get(f"/api/restaurants/{R}/reservations?date={FUTURE}", as_=who), {"owner", "manager"}),
    ("ver el equipo", lambda who: get(f"/api/restaurants/{R}/team", as_=who), {"owner", "manager"}),
    ("ver la cocina", lambda who: get(f"/api/restaurants/{R}/kitchen", as_=who), {"owner", "manager", "waiter", "cook"}),
    ("editar el restaurante", lambda who: patch(f"/api/restaurants/{R}", as_=who, address="Calle Nueva 1"), {"owner"}),
]
for label, action, allowed in ACTIONS:
    for name, uid in ROLES.items():
        resp = action(uid)
        if name in allowed:
            check(f"{name} puede {label}", 200 <= resp.status_code < 300, f"-> {resp.status_code} {resp.get_json()}")
        else:
            check(f"{name} NO puede {label}", err(resp, 403), f"-> {resp.status_code} {resp.get_json()}")

# --- el camarero edita las suyas, mientras no estén facturadas ---------------------------------------------------
mine = order(w, [(CANA, 2)], as_=waiter).get_json()
theirs = order(w, [(CANA, 2)], as_=waiter2).get_json()
check("el camarero añade platos a su comanda", patch(f"/api/orders/{mine['id']}", as_=waiter, add=[{"item_id": PAELLA, "quantity": 1}]).status_code == 200)
check("...y baja la cantidad de uno de sus platos", patch(f"/api/order-items/{line_ids(mine)[0]}", as_=waiter, quantity=1).status_code == 200)
check("...pero no cancela el plato", err(patch(f"/api/order-items/{line_ids(mine)[0]}", as_=waiter, quantity=0), 403))
check("no edita la comanda de otro camarero", err(patch(f"/api/orders/{theirs['id']}", as_=waiter, add=[{"item_id": PAELLA, "quantity": 1}]), 403))
check("pero sí cambia el estado de sus platos y de los de otro", patch(f"/api/order-items/{line_ids(theirs)[0]}", as_=waiter, status="servido").status_code == 200)
check("el camarero factura parte de su comanda", post(f"/api/tables/{T}/bills", as_=waiter, items=[{"order_item_id": line_ids(mine)[0], "quantity": 1}]).status_code == 201)
check("con algo facturado, ya no edita la suya", err(patch(f"/api/orders/{mine['id']}", as_=waiter, add=[{"item_id": PAELLA, "quantity": 1}]), 403))
check("el encargado sí (puede editar cualquiera)", patch(f"/api/orders/{mine['id']}", as_=manager, add=[{"item_id": PAELLA, "quantity": 1}]).status_code == 200)
check("la comanda guarda quién la tomó, no quién la cambió", get(f"/api/orders/{mine['id']}", as_=owner).get_json()["user_id"] == waiter)

# --- el cocinero solo ve los platos de cocina ---------------------------------------------------------------------
drink = new_item(R, "Agua", 1, necesita_cocina=False)
T2 = new_table(R, "Barra")
mixed = order(w, [(PAELLA, 1), (drink, 2)], table=T2).get_json()
only_drink = order(w, [(drink, 1)], table=T2).get_json()
full = get(f"/api/orders/{mixed['id']}", as_=owner).get_json()
check("el propietario ve todos los platos, con la marca de cocina", [x["needs_kitchen"] for x in full["lines"]] == [True, False] and full["total"] == 16.0)
seen = get(f"/api/orders/{mixed['id']}", as_=cook).get_json()
check("el cocinero solo ve los de cocina y sin el total de la comanda entera", [x["name"] for x in seen["lines"]] == ["Paella"] and seen["total"] == 14.0)
check("una comanda sin platos de cocina no existe para el cocinero", err(get(f"/api/orders/{only_drink['id']}", as_=cook), 404))
listed = get(f"/api/tables/{T2}/orders", as_=cook).get_json()
check("tampoco sale en la lista de la mesa", [o["id"] for o in listed] == [mixed["id"]] and all(x["needs_kitchen"] for o in listed for x in o["lines"]))
check("el cocinero no cambia el estado de una bebida", err(patch(f"/api/order-items/{line_ids(full)[1]}", as_=cook, status="servido"), 403, "cocina"))
check("pero sí el de un plato de cocina", patch(f"/api/order-items/{line_ids(full)[0]}", as_=cook, status="en_preparacion").status_code == 200)
check("ni siquiera ve la comanda de bebidas para cambiarla", err(patch(f"/api/orders/{only_drink['id']}", as_=cook, lines=[{"id": line_ids(only_drink)[0], "status": "servido"}]), 403, "cocina"))
check("el camarero cambia también el estado de la bebida", patch(f"/api/order-items/{line_ids(full)[1]}", as_=waiter, status="servido").status_code == 200)

# --- equipo: invitaciones -----------------------------------------------------------------------------------------
owner_name = get(f"/api/users/{owner}").get_json()["username"]
irene = new_user("Irene", "irene@ejemplo.com")
r = post(f"/api/restaurants/{R}/invitations", as_=owner, email="  IRENE@Ejemplo.com ", role_id=role_id("waiter"))
inv, token = r.get_json(), r.get_json().get("token", "")
check("invitar por email", r.status_code == 201 and inv["email"] == "irene@ejemplo.com" and inv["role"]["code"] == "waiter"
      and inv["status"] == "pendiente" and inv["invited_by"] == owner_name and len(token) >= 20, inv)
stored = row(Invitation, inv["id"])
check("el código secreto no se guarda: solo su huella", stored.token_hash != token and len(stored.token_hash) == 64 and token not in str(stored.__dict__))
check("la invitación pendiente sale en el equipo", inv["id"] in [i["id"] for i in get(f"/api/restaurants/{R}/team", as_=owner).get_json()["invitations"]])
check("no se invita dos veces al mismo email", err(post(f"/api/restaurants/{R}/invitations", as_=owner, email="irene@ejemplo.com", role_id=role_id("cook")), 409, "pendiente"))
check("el email es obligatorio", err(post(f"/api/restaurants/{R}/invitations", as_=owner, role_id=role_id("cook")), 400, "email"))
check("el rol debe existir", err(post(f"/api/restaurants/{R}/invitations", as_=owner, email="x@ejemplo.com", role_id=9999), 404, "rol"))
check("el camarero no puede invitar", err(post(f"/api/restaurants/{R}/invitations", as_=waiter, email="y@ejemplo.com", role_id=role_id("cook")), 403))
check("el encargado no puede ofrecer el rol de propietario", err(post(f"/api/restaurants/{R}/invitations", as_=manager, email="z@ejemplo.com", role_id=role_id("owner")), 403, "más privilegios"))
check("el encargado sí puede invitar a otro encargado", post(f"/api/restaurants/{R}/invitations", as_=manager, email="otro.encargado@ejemplo.com", role_id=role_id("manager")).status_code == 201)
mine_list = get(f"/api/users/{irene}/invitations", as_=irene).get_json()
check("la persona invitada la ve en su lista", [(i["restaurant"], i["role"]["name"]) for i in mine_list] == [(get(f"/api/restaurants/{R}").get_json()["name"], "Camarero")])
check("la lista de invitaciones es solo para uno mismo", err(get(f"/api/users/{irene}/invitations", as_=owner), 403))
check("otra cuenta no puede aceptarla", err(post(f"/api/invitations/{inv['id']}/accept", as_=outsider), 403, "otra cuenta"))
r = post(f"/api/invitations/{inv['id']}/accept", as_=irene)
check("aceptar la invitación", r.status_code == 200 and r.get_json()["role"] == "Camarero", r.get_json())
mine_member = get(f"/api/restaurants/{R}/me", as_=irene).get_json()
check("ya trabaja aquí con ese rol", mine_member["role"]["code"] == "waiter")
member_row = [m for m in get(f"/api/restaurants/{R}/team", as_=owner).get_json()["members"] if m["user_id"] == irene][0]
check("queda anotado quién le dio el rol", member_row["assigned_by"] == owner_name)
check("aceptar dos veces", err(post(f"/api/invitations/{inv['id']}/accept", as_=irene), 409, "ya fue aceptada"))
check("ya no está pendiente", get(f"/api/users/{irene}/invitations", as_=irene).get_json() == [])
check("invitar a quien ya trabaja aquí", err(post(f"/api/restaurants/{R}/invitations", as_=owner, email="irene@ejemplo.com", role_id=role_id("cook")), 409, "ya trabaja"))

dan = new_user("Dan", "dan@ejemplo.com")
inv2 = post(f"/api/restaurants/{R}/invitations", as_=owner, email="dan@ejemplo.com", role_id=role_id("cook")).get_json()
check("rechazar una invitación", post(f"/api/invitations/{inv2['id']}/decline", as_=dan).status_code == 200 and row(Invitation, inv2["id"]).status == "rechazada")
check("rechazar dos veces", err(post(f"/api/invitations/{inv2['id']}/decline", as_=dan), 409, "rechazada"))
check("tras rechazar se puede invitar de nuevo", post(f"/api/restaurants/{R}/invitations", as_=owner, email="dan@ejemplo.com", role_id=role_id("cook")).status_code == 201)

inv3 = post(f"/api/restaurants/{R}/invitations", as_=owner, email="rosa@ejemplo.com", role_id=role_id("waiter")).get_json()
rosa = new_user("Rosa", "rosa@ejemplo.com")
check("el camarero no puede revocar", err(post(f"/api/invitations/{inv3['id']}/revoke", as_=waiter), 403))
check("revocar una invitación", post(f"/api/invitations/{inv3['id']}/revoke", as_=owner).status_code == 200 and row(Invitation, inv3["id"]).status == "revocada")
check("una revocada no se puede aceptar", err(post(f"/api/invitations/{inv3['id']}/accept", as_=rosa), 409, "revocada"))

tina = new_user("Tina", "tina@ejemplo.com")
inv4 = post(f"/api/restaurants/{R}/invitations", as_=owner, email="tina@ejemplo.com", role_id=role_id("waiter")).get_json()
preview = get(f"/api/invitations/by-token/{inv4['token']}", as_=NOBODY)
check("quien abre el enlace ve a qué se le invita", preview.status_code == 200 and preview.get_json()["role"]["name"] == "Camarero"
      and preview.get_json()["email"] == "tina@ejemplo.com" and preview.get_json()["restaurant"] == get(f"/api/restaurants/{R}").get_json()["name"])
check("un código desconocido", get("/api/invitations/by-token/inventado", as_=NOBODY).status_code == 404)
check("aceptar por enlace exige ser la cuenta invitada", err(post("/api/invitations/accept", as_=outsider, token=inv4["token"]), 403))
check("aceptar por enlace sin código", err(post("/api/invitations/accept", as_=tina), 400, "código"))
check("aceptar por enlace", post("/api/invitations/accept", as_=tina, token=inv4["token"]).status_code == 200
      and get(f"/api/restaurants/{R}/me", as_=tina).status_code == 200)
inv5 = post(f"/api/restaurants/{R}/invitations", as_=owner, email="nadia@ejemplo.com", role_id=role_id("cook")).get_json()
nadia = new_user("Nadia", "nadia@ejemplo.com")
check("rechazar por enlace", post("/api/invitations/decline", as_=nadia, token=inv5["token"]).status_code == 200 and row(Invitation, inv5["id"]).status == "rechazada")

exp = new_user("Caduca", "caduca@ejemplo.com")
inv6 = post(f"/api/restaurants/{R}/invitations", as_=owner, email="caduca@ejemplo.com", role_id=role_id("waiter")).get_json()
with app.app_context():
    stale = db.session.get(Invitation, inv6["id"])
    stale.expires_at = utcnow() - timedelta(days=1)
    db.session.commit()
check("una invitación caducada ya no aparece", get(f"/api/users/{exp}/invitations", as_=exp).get_json() == [] and row(Invitation, inv6["id"]).status == "caducada")
check("y no se puede aceptar", err(post(f"/api/invitations/{inv6['id']}/accept", as_=exp), 409, "caducado"))
check("al caducar se puede invitar de nuevo", post(f"/api/restaurants/{R}/invitations", as_=owner, email="caduca@ejemplo.com", role_id=role_id("waiter")).status_code == 201)

# sin escalada: si quien invitó ya no puede ofrecer ese rol, la invitación no vale
boss2 = staff(w, "manager", "Beatriz")
lola = new_user("Lola", "lola@ejemplo.com")
inv7 = post(f"/api/restaurants/{R}/invitations", as_=boss2, email="lola@ejemplo.com", role_id=role_id("manager")).get_json()
boss2_membership = [m for m in get(f"/api/restaurants/{R}/team", as_=owner).get_json()["members"] if m["user_id"] == boss2][0]["id"]
check("el propietario degrada a quien invitó", patch(f"/api/restaurants/{R}/team/{boss2_membership}", as_=owner, role_id=role_id("waiter")).status_code == 200)
check("su invitación ya no vale", err(post(f"/api/invitations/{inv7['id']}/accept", as_=lola), 409, "ya no es válida") and row(Invitation, inv7["id"]).status == "revocada")

# --- equipo: añadir directamente (solo desarrollo), cambiar roles, quitar -----------------------------------------
team = get(f"/api/restaurants/{R}/team", as_=owner).get_json()
by_user = {m["user_id"]: m for m in team["members"]}
check("el equipo trae a cada persona con su rol y si se puede tocar", by_user[owner]["is_you"] and by_user[owner]["role"]["code"] == "owner"
      and not by_user[waiter]["is_you"] and by_user[waiter]["editable"])
manager_view = {m["user_id"]: m for m in get(f"/api/restaurants/{R}/team", as_=manager).get_json()["members"]}
check("el encargado no puede tocar al propietario, sí al camarero", manager_view[owner]["editable"] is False and manager_view[waiter]["editable"] is True)
roles_view = {r_["code"]: r_["grantable"] for r_ in get(f"/api/restaurants/{R}/team", as_=manager).get_json()["roles"]}
check("...ni ofrecer ese rol", roles_view == {"owner": False, "manager": True, "waiter": True, "cook": True}, roles_view)
extra_user = new_user("Extra")
check("añadir a una cuenta existente (desarrollo)", post(f"/api/restaurants/{R}/team", as_=owner, user_id=extra_user, role_id=role_id("cook")).status_code == 201)
check("...no dos veces", err(post(f"/api/restaurants/{R}/team", as_=owner, user_id=extra_user, role_id=role_id("cook")), 409, "ya trabaja"))
check("...una cuenta que no existe", err(post(f"/api/restaurants/{R}/team", as_=owner, user_id=99999, role_id=role_id("cook")), 404))
check("el encargado no añade propietarios", err(post(f"/api/restaurants/{R}/team", as_=manager, user_id=new_user("Otro"), role_id=role_id("owner")), 403))
check("el camarero no añade a nadie", err(post(f"/api/restaurants/{R}/team", as_=waiter, user_id=new_user("Otro2"), role_id=role_id("cook")), 403))


def membership_id(uid, as_=owner):
    return [m for m in get(f"/api/restaurants/{R}/team", as_=as_).get_json()["members"] if m["user_id"] == uid][0]["id"]


check("el propietario cambia a un camarero a encargado", patch(f"/api/restaurants/{R}/team/{membership_id(waiter2)}", as_=owner, role_id=role_id("manager")).status_code == 200
      and get(f"/api/restaurants/{R}/me", as_=waiter2).get_json()["role"]["code"] == "manager")
check("el encargado cambia a un camarero a cocinero", patch(f"/api/restaurants/{R}/team/{membership_id(irene)}", as_=manager, role_id=role_id("cook")).status_code == 200)
check("el encargado no toca al propietario", err(patch(f"/api/restaurants/{R}/team/{membership_id(owner)}", as_=manager, role_id=role_id("waiter")), 403))
check("ni hace propietario a nadie", err(patch(f"/api/restaurants/{R}/team/{membership_id(irene)}", as_=manager, role_id=role_id("owner")), 403))
check("el camarero no cambia roles", err(patch(f"/api/restaurants/{R}/team/{membership_id(irene)}", as_=waiter, role_id=role_id("cook")), 403))
check("cambiar al mismo rol no hace nada", patch(f"/api/restaurants/{R}/team/{membership_id(irene)}", as_=owner, role_id=role_id("cook")).status_code == 200)
check("persona que no trabaja aquí", err(patch(f"/api/restaurants/{R}/team/999999", as_=owner, role_id=role_id("cook")), 404))
check("rol que no existe", err(patch(f"/api/restaurants/{R}/team/{membership_id(irene)}", as_=owner, role_id=9999), 404))
check("el encargado quita a un camarero", delete(f"/api/restaurants/{R}/team/{membership_id(tina)}", as_=manager).status_code == 200)
check("quien se quita ya no puede actuar", err(get(f"/api/restaurants/{R}/me", as_=tina), 403))
check("...ni el restaurante le sale en su lista", R not in {x["id"] for x in get(f"/api/users/{tina}/restaurants", as_=tina).get_json()})
check("el encargado no quita al propietario", err(delete(f"/api/restaurants/{R}/team/{membership_id(owner)}", as_=manager), 403))
check("la pertenencia termina, no se borra", count(Membership, Membership.user_id == tina, Membership.ended_at.isnot(None)) == 1)
check("quien vuelve tiene una fila nueva", post(f"/api/restaurants/{R}/team", as_=owner, user_id=tina, role_id=role_id("waiter")).status_code == 201
      and count(Membership, Membership.user_id == tina, Membership.restaurant_id == R) == 2)
check("dejar el restaurante uno mismo", post(f"/api/restaurants/{R}/leave", as_=tina).status_code == 200 and err(get(f"/api/restaurants/{R}/me", as_=tina), 403))

# --- el último propietario ---------------------------------------------------------------------------------------
w3 = new_world(switch=False)
R3, o3 = w3["restaurant"], w3["user"]


def mem3(uid):
    return [m for m in get(f"/api/restaurants/{R3}/team", as_=o3).get_json()["members"] if m["user_id"] == uid][0]["id"]


check("el único propietario no se degrada", err(patch(f"/api/restaurants/{R3}/team/{mem3(o3)}", as_=o3, role_id=role_id("manager")), 409, "al menos un propietario"))
check("ni se quita", err(delete(f"/api/restaurants/{R3}/team/{mem3(o3)}", as_=o3), 409, "al menos un propietario"))
check("ni se va", err(post(f"/api/restaurants/{R3}/leave", as_=o3), 409, "al menos un propietario"))
o3b = staff(w3, "owner", "Segundo propietario")
check("con otro propietario, el primero puede degradarse", patch(f"/api/restaurants/{R3}/team/{mem3(o3)}", as_=o3, role_id=role_id("manager")).status_code == 200)
check("y el que queda ya es el único", err(post(f"/api/restaurants/{R3}/leave", as_=o3b), 409, "al menos un propietario"))
check("un encargado no puede nombrar propietario", err(patch(f"/api/restaurants/{R3}/team/{mem3(o3)}", as_=o3, role_id=role_id("owner")), 403))
check("el propietario sí puede devolverle el rol", patch(f"/api/restaurants/{R3}/team/{mem3(o3)}", as_=o3b, role_id=role_id("owner")).status_code == 200)

# --- cada restaurante, aparte ------------------------------------------------------------------------------------
w2 = new_world(switch=False)
R2, T_2 = w2["restaurant"], w2["table"]
check("un encargado de un restaurante no actúa en otro", all(err(resp, 403) for resp in (
    order(w2, [(w2["cana"], 1)], as_=manager),
    get(f"/api/restaurants/{R2}/team", as_=manager),
    patch(f"/api/menu/{w2['cana']}", as_=manager, price=5),
    post(f"/api/tables/{T_2}/bills", as_=manager),
    get(f"/api/tables/{T_2}", as_=manager),
)))
check("y sus privilegios allí son los de su rol allí: ninguno", err(get(f"/api/restaurants/{R2}/me", as_=manager), 403))
second_job = post(f"/api/restaurants/{R2}/team", as_=w2["user"], user_id=waiter, role_id=role_id("manager"))
check("una persona puede tener otro rol en otro restaurante", second_job.status_code == 201
      and get(f"/api/restaurants/{R2}/me", as_=waiter).get_json()["role"]["code"] == "manager"
      and get(f"/api/restaurants/{R}/me", as_=waiter).get_json()["role"]["code"] == "waiter")
check("y sus restaurantes son los dos", {R, R2} <= {x["id"] for x in get(f"/api/users/{waiter}/restaurants", as_=waiter).get_json()})

# --- reservas: clientes sin usuario, personal con privilegio -----------------------------------------------------
luis = new_customer("Luis")
res = post("/api/reservations", as_=NOBODY, customer_id=luis, table_id=T, date=FUTURE, time="21:00").get_json()
check("el cocinero no cancela reservas", err(post(f"/api/reservations/{res['id']}/cancel", as_=cook), 403))
check("el camarero tampoco", err(post(f"/api/reservations/{res['id']}/cancel", as_=waiter), 403))
check("el encargado sí", post(f"/api/reservations/{res['id']}/cancel", as_=manager).status_code == 200)
res2 = post("/api/reservations", as_=NOBODY, customer_id=luis, table_id=T, date=FUTURE, time="22:00").get_json()
check("el cliente cancela la suya (sin usuario, como en su app)", post(f"/api/reservations/{res2['id']}/cancel", as_=NOBODY).status_code == 200)
check("la carta, las mesas y los restaurantes son públicos", all(get(path, as_=NOBODY).status_code == 200 for path in (
    f"/api/restaurants/{R}", f"/api/restaurants/{R}/tables", f"/api/restaurants/{R}/menu", f"/api/restaurants/{R}/menu/sections",
    f"/api/restaurants/{R}/facilities", "/api/restaurants")))
check("pero las comandas, las facturas y el equipo no", all(err(get(path, as_=NOBODY), 401) for path in (
    f"/api/tables/{T}/orders", f"/api/restaurants/{R}/bills", f"/api/restaurants/{R}/team", f"/api/restaurants/{R}/kitchen")))

# --- simultaneidad (solo con PostgreSQL): dos propietarios no pueden degradarse a la vez y dejar el restaurante sin ninguno ---
if kind != "sqlite":
    import threading

    for _ in range(5):
        wr = new_world(switch=False)
        rr, first = wr["restaurant"], wr["user"]
        second = staff(wr, "owner", "Segundo")
        ids = {m["user_id"]: m["id"] for m in get(f"/api/restaurants/{rr}/team", as_=first).get_json()["members"]}
        gate, codes = threading.Barrier(2), []

        def demote(actor, target):
            client = app.test_client()
            gate.wait()
            codes.append(client.patch(f"/api/restaurants/{rr}/team/{ids[target]}", json={"role_id": role_id("manager")}, headers={"X-User-Id": str(actor)}).status_code)

        threads = [threading.Thread(target=demote, args=(first, second)), threading.Thread(target=demote, args=(second, first))]
        for th in threads:
            th.start()
        for th in threads:
            th.join()
        with app.app_context():
            owners = (Membership.query.join(Role, Role.id == Membership.role_id)
                      .filter(Membership.restaurant_id == rr, Membership.ended_at.is_(None), Role.all_privileges.is_(True)).count())
        check("dos propietarios que se degradan a la vez: siempre queda uno", owners >= 1 and 200 in codes, (codes, owners))

finish()
