"""Pruebas de categorías, platos en categorías, disponibilidad, horarios de la carta (con el reloj simulado), la carta
pública por secciones, zonas y cocina.

Desde la raíz del repositorio:
    python tests/test_menu_zones.py
    TEST_DATABASE_URL=postgresql://usuario:clave@host/base_vacia python tests/test_menu_zones.py postgres
"""
from datetime import date, time

from support import *  # noqa: F401,F403
from support import STATE, finish
import backend.categories.service as categories_service  # noqa: E402

print(f"== Carta, zonas y cocina sobre {kind}")

MONDAY, SATURDAY = date(2099, 5, 4), date(2099, 5, 9)
assert MONDAY.weekday() == 0 and SATURDAY.weekday() == 5
real_local_now = categories_service.local_now


def at(day, hour, minute=0):
    """Simula la hora local del restaurante."""
    categories_service.local_now = lambda restaurant: (day, time(hour, minute))


w = new_world()
R, T, CANA, PAELLA = w["restaurant"], w["table"], w["cana"], w["paella"]
waiter, cook = staff(w, "waiter"), staff(w, "cook")
neighbour = new_world(switch=False)  # otro restaurante, para comprobar que nada se mezcla
act(w)


def cat(name, **extra):
    r = post(f"/api/restaurants/{R}/categories", name=name, **extra)
    assert r.status_code == 201, r.get_json()
    return r.get_json()["id"]


def sections(as_=NOBODY):
    return get(f"/api/restaurants/{R}/menu/sections", as_=as_).get_json()["sections"]


# --- categorías ---------------------------------------------------------------------------------------------------
r = post(f"/api/restaurants/{R}/categories", name="  Desayunos ", position=1)
desayunos = r.get_json()
check("crear categoría", r.status_code == 201 and desayunos["name"] == "Desayunos" and desayunos["position"] == 1 and desayunos["active"] is True
      and desayunos["visible_menu"] is True and desayunos["archived"] is False and desayunos["item_ids"] == [] and desayunos["schedules"] == []
      and desayunos["visible_now"] is True, desayunos)
D = desayunos["id"]
check("nombre duplicado (otra capitalización)", err(post(f"/api/restaurants/{R}/categories", name="DESAYUNOS"), 409, "Ya hay una categoría"))
check("el mismo nombre en otro restaurante es válido", post(f"/api/restaurants/{neighbour['restaurant']}/categories", as_=neighbour["user"], name="Desayunos").status_code == 201)
check("nombre obligatorio", err(post(f"/api/restaurants/{R}/categories", name=""), 400, "obligatorio"))
check("orden fuera de rango", err(post(f"/api/restaurants/{R}/categories", name="X", position=10000), 400, "entre 0 y 9999"))
check("el camarero no gestiona categorías", err(post(f"/api/restaurants/{R}/categories", as_=waiter, name="Z"), 403))
P = cat("Principales", position=2)
B = cat("Bebidas", position=3)
S = cat("Postres", position=4, visible_menu=False)
check("la lista sale por orden", [c["name"] for c in get(f"/api/restaurants/{R}/categories").get_json()] == ["Desayunos", "Principales", "Bebidas", "Postres"])
check("el camarero no ve la lista de gestión", err(get(f"/api/restaurants/{R}/categories", as_=waiter), 403))
r = patch(f"/api/categories/{D}", name="Desayunos y meriendas", position=0, active=False, visible_menu=True)
check("editar categoría", r.status_code == 200 and r.get_json()["name"] == "Desayunos y meriendas" and r.get_json()["active"] is False and r.get_json()["position"] == 0)
patch(f"/api/categories/{D}", name="Desayunos", active=True)
check("renombrar a un nombre ocupado", err(patch(f"/api/categories/{P}", name="bebidas"), 409))
check("orden no válido", err(patch(f"/api/categories/{P}", position=-1), 400))
check("get de una categoría", get(f"/api/categories/{P}").get_json()["name"] == "Principales" and get("/api/categories/99999").status_code == 404)
extra = cat("Temporal")
check("retirar una categoría = archivarla", delete(f"/api/categories/{extra}").status_code == 200 and row(Category, extra).deleted_at is not None)
check("la archivada no se ve ni se puede abrir", extra not in {c["id"] for c in get(f"/api/restaurants/{R}/categories").get_json()}
      and get(f"/api/categories/{extra}").status_code == 404)
check("lista de retiradas", [c["id"] for c in get(f"/api/restaurants/{R}/categories?archived=1").get_json()] == [extra])
cat("Temporal")
check("restaurar con otra activa del mismo nombre", err(post(f"/api/categories/{extra}/restore"), 409, "Ya hay una categoría"))
check("restaurar una que no está archivada", post(f"/api/categories/{P}/restore").status_code == 404)

# --- platos en categorías -----------------------------------------------------------------------------------------
tortilla = new_item(R, "Tortilla", 3)
r = put(f"/api/menu/{tortilla}/categories", categories=[P, D])
check("poner un plato en categorías", r.status_code == 200 and r.get_json()["category_ids"] == [D, P], r.get_json())
check("el plato sale en las listas de sus categorías", get(f"/api/categories/{D}").get_json()["item_ids"] == [tortilla] and tortilla in get(f"/api/categories/{P}").get_json()["item_ids"])
put(f"/api/menu/{tortilla}/categories", categories=[{"category_id": D, "position": 2, "visible_menu": False}, P])
with app.app_context():
    row_d = ItemCategory.query.filter_by(item_id=tortilla, category_id=D).one()
    check("posición y visibilidad por categoría", (row_d.position, row_d.visible_menu) == (2, False))
put(f"/api/menu/{tortilla}/categories", categories=[D])
with app.app_context():
    check("quitar una categoría borra el enlace de verdad y conserva los demás", ItemCategory.query.filter_by(item_id=tortilla).count() == 1
          and ItemCategory.query.filter_by(item_id=tortilla, category_id=D).one().position == 2)
check("categorías con formato no válido", err(put(f"/api/menu/{tortilla}/categories", categories="D"), 400, "lista"))
check("una categoría que no existe", err(put(f"/api/menu/{tortilla}/categories", categories=[99999]), 404, "no existe"))
foreign = post(f"/api/restaurants/{neighbour['restaurant']}/categories", as_=neighbour["user"], name="Ajena").get_json()["id"]
check("una categoría de otro restaurante", err(put(f"/api/menu/{tortilla}/categories", categories=[foreign]), 404))
check("una categoría archivada", err(put(f"/api/menu/{tortilla}/categories", categories=[extra]), 404))
check("el camarero no cambia categorías", err(put(f"/api/menu/{tortilla}/categories", as_=waiter, categories=[]), 403))
put(f"/api/menu/{tortilla}/categories", categories=[P, D])

# --- cuándo se puede pedir un plato ---------------------------------------------------------------------------------
solo_a = new_item(R, "Solo en A", 1)
en_dos = new_item(R, "En dos", 1)
sin_cat = new_item(R, "Sin categoría", 1)
parado = new_item(R, "Parado", 1)
patch(f"/api/menu/{parado}", active=False)
put(f"/api/menu/{solo_a}/categories", categories=[B])
put(f"/api/menu/{en_dos}/categories", categories=[B, P])
patch(f"/api/categories/{B}", active=False)
free = {i["name"]: i["available"] for i in get(f"/api/restaurants/{R}/menu").get_json()}
check("con su única categoría agotada, el plato no está disponible", free["Solo en A"] is False and get(f"/api/menu/{solo_a}").get_json()["active"] is True)
check("con otra categoría disponible, sí", free["En dos"] is True)
check("sin categorías, depende solo del plato", free["Sin categoría"] is True and free["Parado"] is False)
check("no se puede pedir lo agotado por su categoría", err(order(w, [(solo_a, 1)]), 409, "no está disponible"))
check("ni lo que está parado", err(order(w, [(parado, 1)]), 409, "no está disponible"))
check("lo que está en otra categoría activa, sí", order(w, [(en_dos, 1)]).status_code == 201)
patch(f"/api/categories/{B}", active=True)
check("al volver a estar disponible la categoría, se puede pedir", order(w, [(solo_a, 1)]).status_code == 201)
patch(f"/api/categories/{B}", active=False)
delete(f"/api/categories/{B}")
check("una categoría archivada ya no cuenta: el plato queda libre", get(f"/api/menu/{solo_a}").get_json()["available"] is True and get(f"/api/menu/{solo_a}").get_json()["category_ids"] == [])
post(f"/api/categories/{B}/restore")
patch(f"/api/categories/{B}", active=True)

# --- la carta pública, por secciones ---------------------------------------------------------------------------------
owner4 = new_user("Dueña de la carta")
R4 = new_restaurant(owner4)
table4 = new_table(R4)
act(owner4)
w4 = {"user": owner4, "restaurant": R4, "table": table4}
c = lambda name, **extra: post(f"/api/restaurants/{R4}/categories", name=name, **extra).get_json()["id"]  # noqa: E731
cd, cp, cs, cb, cv = c("Desayunos", position=0), c("Principales", position=1), c("Postres", position=2, visible_menu=False), c("Bebidas", position=3, active=False), c("Vacía", position=4)
tostada, tortilla4, paella4, tarta, agua, secreto, suelto, agotado, retirado = (new_item(R4, n, p) for n, p in (
    ("Tostada", 2), ("Tortilla", 3), ("Paella", 14), ("Tarta", 4), ("Agua", 1), ("Secreto", 9), ("Suelto", 5), ("Agotado", 6), ("Retirado", 7)))
for item, cats in ((tostada, [cd]), (tortilla4, [cd, cp]), (paella4, [cp]), (tarta, [cs]), (agua, [cb]), (secreto, [cp]), (agotado, [cp]), (retirado, [cp])):
    put(f"/api/menu/{item}/categories", categories=cats)
put(f"/api/menu/{secreto}/categories", categories=[{"category_id": cp, "visible_menu": False}])
put(f"/api/menu/{tostada}/categories", categories=[{"category_id": cd, "position": 0}])
put(f"/api/menu/{tortilla4}/categories", categories=[{"category_id": cd, "position": 1}, cp])
patch(f"/api/menu/{agotado}", active=False)
delete(f"/api/menu/{retirado}")
result = get(f"/api/restaurants/{R4}/menu/sections", as_=NOBODY).get_json()
names = [s["name"] for s in result["sections"]]
check("la carta enseña las categorías visibles, por orden, y al final «Otros»", names == ["Desayunos", "Principales", "Bebidas", "Otros"], names)
by_name = {s["name"]: s for s in result["sections"]}
check("una categoría oculta no se enseña, ni la vacía", "Postres" not in by_name and "Vacía" not in by_name)
check("platos de una sección: por posición y nombre", [i["name"] for i in by_name["Desayunos"]["items"]] == ["Tostada", "Tortilla"])
check("un plato oculto en su categoría o retirado no sale; uno agotado sale como no disponible",
      [(i["name"], i["available"]) for i in by_name["Principales"]["items"]] == [("Agotado", False), ("Paella", True), ("Tortilla", True)], by_name["Principales"]["items"])
check("una categoría agotada se enseña con sus platos no disponibles", by_name["Bebidas"]["available"] is False and by_name["Bebidas"]["items"] == [
    {"id": agua, "name": "Agua", "description": None, "price": 1.0, "available": False}])
check("los platos sin categoría, al final", [i["name"] for i in by_name["Otros"]["items"]] == ["Suelto"] and by_name["Otros"]["id"] is None)
check("la zona horaria viaja con la carta", result["timezone"] == "Europe/Madrid")
R5 = new_restaurant(owner4)
for name in ("Uno", "Dos"):
    new_item(R5, name, 1)
loose_only = get(f"/api/restaurants/{R5}/menu/sections", as_=NOBODY).get_json()["sections"]
check("si solo hay platos sin categoría, una sección sin título", len(loose_only) == 1 and loose_only[0]["name"] is None and len(loose_only[0]["items"]) == 2)

# --- horarios de la carta ---------------------------------------------------------------------------------------------
patch(f"/api/categories/{cb}", active=True)


def sections4():
    return [s["name"] for s in get(f"/api/restaurants/{R4}/menu/sections", as_=NOBODY).get_json()["sections"]]


r = put(f"/api/categories/{cd}/schedules", schedules=[{"days": [0, 1, 2, 3, 4], "starts_at": "08:00", "ends_at": "11:00"}])
check("poner un horario", r.status_code == 200 and r.get_json()["schedules"][0]["days"] == [0, 1, 2, 3, 4]
      and (r.get_json()["schedules"][0]["starts_at"], r.get_json()["schedules"][0]["ends_at"]) == ("08:00", "11:00"), r.get_json())


def shown(day, hour, minute=0):
    at(day, hour, minute)
    return "Desayunos" in sections4()


check("dentro del horario, un lunes a las 9:30", shown(MONDAY, 9, 30))
check("la hora de inicio cuenta (8:00)", shown(MONDAY, 8, 0))
check("la hora de fin no (11:00)", not shown(MONDAY, 11, 0))
check("antes y después", not shown(MONDAY, 7, 59) and not shown(MONDAY, 12, 0))
check("otro día de la semana (sábado)", not shown(SATURDAY, 9, 30))
at(MONDAY, 12)
listing = {x["name"]: x for x in get(f"/api/restaurants/{R4}/categories").get_json()}
check("la lista de gestión dice si se enseña ahora", listing["Desayunos"]["visible_now"] is False and listing["Principales"]["visible_now"] is True
      and listing["Postres"]["visible_now"] is False)
put(f"/api/categories/{cd}/schedules", schedules=[
    {"days": [0, 1, 2, 3, 4], "starts_at": "08:00", "ends_at": "11:00"},
    {"days": [5, 6], "starts_at": "09:00", "ends_at": "13:00"},
])
check("varios horarios", shown(SATURDAY, 9, 30) and shown(MONDAY, 10, 0) and not shown(SATURDAY, 13, 0))
put(f"/api/categories/{cd}/schedules", schedules=[{"days": [0], "starts_at": "13:00"}])
check("solo hora de inicio: hasta el final del día", shown(MONDAY, 13, 0) and shown(MONDAY, 23, 59) and not shown(MONDAY, 12, 59))
put(f"/api/categories/{cd}/schedules", schedules=[{"days": [0], "ends_at": "11:00"}])
check("solo hora de fin: desde el principio del día", shown(MONDAY, 0, 0) and not shown(MONDAY, 11, 0))
put(f"/api/categories/{cd}/schedules", schedules=[{"days": [0]}])
check("sin horas: todo el día, solo esos días", shown(MONDAY, 15) and not shown(SATURDAY, 15))
check("reemplazar no deja horarios antiguos", count(MenuSchedule, MenuSchedule.category_id == cd) == 1)
put(f"/api/categories/{cd}/schedules", schedules=[])
check("sin horarios, siempre", shown(SATURDAY, 3) and count(MenuSchedule, MenuSchedule.category_id == cd) == 0)
put(f"/api/categories/{cd}/schedules", schedules=[{"days": [0], "starts_at": "08:00", "ends_at": "11:00"}])
at(MONDAY, 12)
check("el personal puede pedir un plato fuera de su horario", order(w4, [(tostada, 1)]).status_code == 201)
for label, payload, fragment in (
    ("sin días", {"days": [], "starts_at": "08:00"}, "al menos un día"),
    ("día fuera de rango", {"days": [7]}, "0 (lunes)"),
    ("día booleano", {"days": [True]}, "0 (lunes)"),
    ("días sin lista", {"days": 3}, "al menos un día"),
    ("inicio igual al fin", {"days": [0], "starts_at": "10:00", "ends_at": "10:00"}, "anterior"),
    ("inicio posterior al fin", {"days": [0], "starts_at": "12:00", "ends_at": "10:00"}, "anterior"),
    ("hora no válida", {"days": [0], "starts_at": "25:00"}, "hora"),
):
    check(f"horario no válido: {label}", err(put(f"/api/categories/{cd}/schedules", schedules=[payload]), 400, fragment))
check("horarios que no son una lista", err(put(f"/api/categories/{cd}/schedules", schedules="siempre"), 400, "lista"))
check("cada horario debe ser un objeto", err(put(f"/api/categories/{cd}/schedules", schedules=[3]), 400))
check("demasiados horarios", err(put(f"/api/categories/{cd}/schedules", schedules=[{"days": [0]}] * 21), 400, "20"))
check("un horario no válido no borra los buenos", count(MenuSchedule, MenuSchedule.category_id == cd) == 1)
check("el camarero no cambia horarios", err(put(f"/api/categories/{cd}/schedules", as_=waiter, schedules=[]), 403))
categories_service.local_now = real_local_now
act(w)

# --- zonas ----------------------------------------------------------------------------------------------------------------
r = post(f"/api/restaurants/{R}/facilities", name="  Terraza ", location_type="exterior", description="Junto a la calle")
zone = r.get_json()
check("crear una zona", r.status_code == 201 and zone["name"] == "Terraza" and zone["location_type"] == "exterior" and zone["description"] == "Junto a la calle", zone)
Z = zone["id"]
check("nombre de zona duplicado", err(post(f"/api/restaurants/{R}/facilities", name="TERRAZA"), 409, "Ya hay una zona"))
check("nombre de zona obligatorio", err(post(f"/api/restaurants/{R}/facilities", name=""), 400, "obligatorio"))
check("el camarero no crea zonas", err(post(f"/api/restaurants/{R}/facilities", as_=waiter, name="Sala"), 403))
sala = post(f"/api/restaurants/{R}/facilities", name="Sala").get_json()["id"]
check("las zonas se listan sin identificarse, por nombre", [f["name"] for f in get(f"/api/restaurants/{R}/facilities", as_=NOBODY).get_json()] == ["Sala", "Terraza"])
check("editar una zona", patch(f"/api/facilities/{Z}", name="Terraza grande", location_type="").get_json()["name"] == "Terraza grande")
check("renombrar a un nombre ocupado", err(patch(f"/api/facilities/{Z}", name="sala"), 409))
patch(f"/api/facilities/{Z}", name="Terraza")
check("el camarero no edita zonas", err(patch(f"/api/facilities/{Z}", as_=waiter, name="X"), 403))
t_a = new_table(R, "Mesa T1", facility_id=Z)
t_b = new_table(R, "Mesa T2", facility_id=Z)
t_c = new_table(R, "Mesa S1", facility_id=sala)
tables = {t["name"]: t["facility_id"] for t in get(f"/api/restaurants/{R}/tables", as_=NOBODY).get_json()}
check("las mesas traen su zona", tables["Mesa T1"] == Z and tables["Mesa S1"] == sala and tables[get(f"/api/tables/{T}").get_json()["name"]] is None)
check("cambiar la zona de una mesa", patch(f"/api/tables/{t_a}", facility_id=sala).get_json()["facility_id"] == sala)
check("quitarle la zona", patch(f"/api/tables/{t_a}", facility_id=None).get_json()["facility_id"] is None)
patch(f"/api/tables/{t_a}", facility_id=Z)
foreign_zone = post(f"/api/restaurants/{neighbour['restaurant']}/facilities", as_=neighbour["user"], name="Ajena").get_json()["id"]
check("una zona de otro restaurante", err(patch(f"/api/tables/{t_a}", facility_id=foreign_zone), 404, "no existe en este restaurante"))
check("una zona que no existe", err(patch(f"/api/tables/{t_a}", facility_id=99999), 404, "no existe en este restaurante"))
check("una zona con formato no válido", err(patch(f"/api/tables/{t_a}", facility_id="terraza"), 400))
check("eliminar una zona = archivarla, y sus mesas quedan sin zona", delete(f"/api/facilities/{Z}").status_code == 200
      and row(Facility, Z).deleted_at is not None
      and {t["name"]: t["facility_id"] for t in get(f"/api/restaurants/{R}/tables", as_=NOBODY).get_json()}["Mesa T1"] is None)
check("la zona archivada ya no se lista ni se asigna", Z not in {f["id"] for f in get(f"/api/restaurants/{R}/facilities").get_json()}
      and err(patch(f"/api/tables/{t_a}", facility_id=Z), 404) and delete(f"/api/facilities/{Z}").status_code == 404)
check("las mesas siguen existiendo", get(f"/api/tables/{t_a}").status_code == 200)

# --- cocina ---------------------------------------------------------------------------------------------------------------
wk = new_world()
RK, TK, CK, PK = wk["restaurant"], wk["table"], wk["cana"], wk["paella"]
agua_k = new_item(RK, "Agua", 1, necesita_cocina=False)
TK2 = new_table(RK, "Barra")
check("un plato nuevo pasa por cocina salvo que se diga lo contrario", get(f"/api/menu/{CK}").get_json()["necesita_cocina"] is True and get(f"/api/menu/{agua_k}").get_json()["necesita_cocina"] is False)
check("valor no válido de necesita_cocina", err(post(f"/api/restaurants/{RK}/menu", name="X", price=1, necesita_cocina="quizá"), 400))
o1 = order(wk, [(CK, 2), (PK, 1)], table=TK).get_json()
o2 = order(wk, [(agua_k, 1), (PK, 1)], table=TK2).get_json()
kitchen = get(f"/api/restaurants/{RK}/kitchen").get_json()
lines = kitchen["lines"]
table_name = get(f"/api/tables/{TK}").get_json()["name"]
check("la cocina lista solo platos de cocina, del más antiguo al más reciente", [(x["name"], x["quantity"], x["table"]) for x in lines] ==
      [("Caña", 2, table_name), ("Paella", 1, table_name), ("Paella", 1, "Barra")], lines)
check("cada plato trae estado y hora, y la respuesta la hora del servidor", all(x["status"] == "pedido" and x["ordered_at"] for x in lines) and kitchen["now"])
check("la cocina no ve las bebidas", "Agua" not in [x["name"] for x in lines])
first = lines[0]["id"]
patch(f"/api/order-items/{first}", status="en_preparacion")
check("al cambiar el estado sigue en la cocina con su nuevo estado y hora", get(f"/api/restaurants/{RK}/kitchen").get_json()["lines"][0]["status"] == "en_preparacion"
      and get(f"/api/restaurants/{RK}/kitchen").get_json()["lines"][0]["status_updated_at"])
patch(f"/api/order-items/{first}", status="listo_para_servir")
check("listo para servir también está en marcha", get(f"/api/restaurants/{RK}/kitchen").get_json()["lines"][0]["status"] == "listo_para_servir")
patch(f"/api/order-items/{first}", status="servido")
check("servido sale de la cocina", first not in [x["id"] for x in get(f"/api/restaurants/{RK}/kitchen").get_json()["lines"]])
second = get(f"/api/restaurants/{RK}/kitchen").get_json()["lines"][0]["id"]
patch(f"/api/order-items/{second}", quantity=0)
check("un plato cancelado sale de la cocina", second not in [x["id"] for x in get(f"/api/restaurants/{RK}/kitchen").get_json()["lines"]])
patch(f"/api/menu/{PK}", necesita_cocina=False)
check("si el plato deja de pasar por cocina, sus pedidos salen de la lista", get(f"/api/restaurants/{RK}/kitchen").get_json()["lines"] == [])
patch(f"/api/menu/{PK}", necesita_cocina=True)
check("y vuelven si se vuelve a marcar (solo los que seguían en marcha)", [(x["name"], x["table"]) for x in get(f"/api/restaurants/{RK}/kitchen").get_json()["lines"]] == [("Paella", "Barra")])
check("el cocinero de otro restaurante no la ve", err(get(f"/api/restaurants/{RK}/kitchen", as_=cook), 403))
check("la cocina de un restaurante que no existe", get("/api/restaurants/99999/kitchen").status_code == 404)

finish()
