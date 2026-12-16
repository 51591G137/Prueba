"""Prueba de navegador (Chromium sin ventana) de las dos apps contra el servidor real: recorre el trabajo de un día
(menú, comandas, estado de los platos, facturas parciales, anulación, cobros, reservas...) y falla ante cualquier
error de JavaScript.

Necesita Playwright:   pip install playwright && playwright install chromium
Desde la raíz del repositorio:
    python tests/e2e_browser.py [carpeta para las capturas de pantalla]
Con una base SQLite temporal, o con la que indique TEST_DATABASE_URL (debe estar VACÍA).
E2E_SERVER_PYTHON elige el intérprete que arranca el servidor (por defecto, el mismo que ejecuta esta prueba).
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.request

from playwright.sync_api import expect, sync_playwright

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHOTS = sys.argv[1] if len(sys.argv) > 1 else tempfile.mkdtemp(prefix="capturas_")
os.makedirs(SHOTS, exist_ok=True)
PORT = 5055
BASE = f"http://127.0.0.1:{PORT}"
DATABASE_URL = os.environ.get("TEST_DATABASE_URL") or "sqlite:///" + os.path.join(tempfile.mkdtemp(), "e2e.db")
server = subprocess.Popen(
    [os.environ.get("E2E_SERVER_PYTHON", sys.executable), "-c",
     "import warnings; warnings.filterwarnings('ignore'); import os; from backend import create_app; "
     f"create_app({{'DATABASE_URL': {DATABASE_URL!r}}}).run(port={PORT}, threaded=True)"],
    cwd=REPO, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
for _ in range(60):
    try:
        urllib.request.urlopen(BASE + "/health", timeout=1)
        break
    except Exception:
        time.sleep(0.5)
else:
    server.kill()
    sys.exit("el servidor no arrancó")

steps = 0
errors = []


def step(label):
    global steps
    steps += 1
    print(f"  {steps:02d} {label}", flush=True)


def api(path):
    return json.load(urllib.request.urlopen(BASE + path))


try:
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 390, "height": 800})
        page.on("pageerror", lambda e: errors.append(f"JS: {e}"))
        page.on("console", lambda m: errors.append(f"consola: {m.text}") if m.type == "error" and "409 (CONFLICT)" not in m.text else None)  # el único 409 esperado es el del último paso
        page.set_default_timeout(8000)

        def shot(name):
            page.screenshot(path=os.path.join(SHOTS, f"{name}.png"), full_page=True)

        def tap(text, exact=False, role="button"):
            # sin avisos viejos en pantalla: así «toast_has» espera siempre al aviso de esta pulsación
            page.evaluate("document.querySelectorAll('.toast').forEach((e) => e.remove())")
            page.get_by_role(role, name=text, exact=exact).first.click()

        def see(text):
            expect(page.get_by_text(text).first).to_be_visible()

        def toast_has(text):
            expect(page.locator(".toast")).to_contain_text(text)

        def form(heading):
            """El formulario que contiene ese título (hay pantallas con varios formularios con campos «Nombre»)."""
            return page.locator("form").filter(has=page.get_by_role("heading", name=heading))

        def confirm(label):
            page.locator("dialog").get_by_role("button", name=label).click()

        # ---------- App de restaurante ----------
        page.goto(BASE + "/restaurante/")
        step("usuarios: crear Ana")
        page.get_by_label("Nombre de usuario").fill("Ana")
        tap("Crear usuario")
        see("Tus restaurantes")

        step("restaurante: se crea con zona horaria por defecto y su creador lo ve")
        expect(page.get_by_label("Zona horaria")).to_have_value("Europe/Madrid")
        page.get_by_label("Nombre", exact=True).fill("La Paella")
        tap("Crear restaurante")
        see("Restaurante creado")
        page.get_by_role("link", name="La Paella").click()
        see("Mesas")

        step("cobros: dos métodos de pago")
        page.get_by_role("link", name="Cobros").click()
        expect(page.get_by_role("heading", name="Nuevo método de pago")).to_be_visible()
        for name in ("Efectivo", "Tarjeta"):
            form("Nuevo método de pago").get_by_label("Nombre").fill(name)
            tap("Añadir método de pago")
            toast_has("Método de pago añadido")
        see("Efectivo")

        step("menú: platos nuevos")
        page.get_by_role("link", name="Menú").click()
        expect(page.get_by_role("heading", name="Nuevo plato")).to_be_visible()
        for name, price in (("Caña", "2.5"), ("Paella", "14"), ("Sopa", "6")):
            form("Nuevo plato").get_by_label("Nombre").fill(name)
            page.get_by_label("Precio (€)").fill(price)
            tap("Añadir al menú")
            toast_has("Añadido al menú")
        see("Paella")

        step("menú: marcar un plato como agotado y verlo en la carta")
        page.get_by_role("link", name="Sopa").click()
        page.get_by_label("Disponible ahora").uncheck()
        tap("Guardar cambios")
        see("Mesas") if False else None
        expect(page.get_by_text("Agotado").first).to_be_visible()

        step("menú: retirar un plato y restaurarlo desde «Platos retirados»")
        page.get_by_role("link", name="Sopa").click()
        tap("Retirar plato")
        confirm("Retirar plato")
        see("Platos retirados (1)")
        page.get_by_text("Platos retirados (1)").click()
        tap("Restaurar Sopa")
        toast_has("vuelve a estar en el menú")
        expect(page.get_by_text("Platos retirados")).to_have_count(0)
        shot("01-menu")

        step("categorías: crear «Desayunos», poner la caña en ella y darle un horario")
        form("Nueva categoría").get_by_label("Nombre").fill("Desayunos")
        tap("Crear categoría")
        toast_has("Categoría creada")
        page.get_by_role("link", name="Caña").first.click()
        page.get_by_label("Desayunos").check()
        tap("Guardar cambios")
        toast_has("Cambios guardados")
        page.get_by_role("link", name="Desayunos").click()
        see("Platos de esta categoría")
        expect(page.get_by_role("link", name="Caña")).to_be_visible()
        tap("Añadir horario")
        page.get_by_label("Desde, horario 1").fill("00:00")  # desde las 00:00 hasta el final del día: siempre visible
        tap("Guardar horarios")
        toast_has("Horarios guardados")
        shot("01b-categoria")
        page.goto(BASE + "/restaurante/#/u/1/r/1/menu")
        expect(page.get_by_role("heading", name="Nueva categoría")).to_be_visible()

        step("mesas: crear Mesa 1")
        page.get_by_role("link", name="Mesas").click()
        expect(page.get_by_role("heading", name="Nueva mesa")).to_be_visible()
        form("Nueva mesa").get_by_label("Nombre").fill("Mesa 1")
        tap("Añadir mesa")
        toast_has("Mesa añadida")
        page.get_by_role("link", name="Mesa 1").first.click()
        see("Libre")

        step("zonas: crear «Terraza» y poner la Mesa 1 en ella")
        page.goto(BASE + "/restaurante/#/u/1/r/1/mesas")
        expect(page.get_by_role("heading", name="Nueva zona")).to_be_visible()
        form("Nueva zona").get_by_label("Nombre").fill("Terraza")
        tap("Crear zona")
        toast_has("Zona creada")
        page.get_by_role("link", name="Editar Mesa 1").click()
        expect(page.get_by_role("heading", name="Mesa 1")).to_be_visible()  # ya estamos en la pantalla de editar
        page.get_by_label("Zona").select_option(label="Terraza")
        tap("Guardar cambios")
        toast_has("Cambios guardados")
        expect(page.get_by_role("heading", name="Terraza", level=3)).to_be_visible()
        page.get_by_role("link", name="Mesa 1").first.click()
        see("Libre")

        step("comanda: 3 cañas y 1 paella; la sopa agotada no se puede pedir")
        page.get_by_role("link", name="Nueva comanda").click()
        see("Agotado")
        for _ in range(3):
            tap("Añadir Caña")
        tap("Añadir Paella")
        shot("02-comanda-nueva")
        tap("Crear comanda")
        toast_has("Comanda creada")
        see("3 × Caña")
        see("1 × Paella")
        see("Ocupada")

        step("estado por plato: la paella pasa a «En preparación»")
        page.get_by_label("Estado de Paella").select_option("en_preparacion")
        expect(page.get_by_label("Estado de Paella")).to_have_value("en_preparacion")
        expect(page.locator(".order-head .chip")).to_have_text("Pedido")  # la comanda sigue «Pedido» por las cañas
        page.get_by_label("Estado de Caña").select_option("servido")
        page.get_by_label("Estado de Paella").select_option("servido")
        expect(page.locator(".order-head .chip")).to_have_text("Servido")

        step("quitar una caña: 3 -> 2")
        tap("Quitar 1")
        see("2 × Caña")

        step("añadir platos a la misma comanda")
        page.get_by_role("link", name="Añadir platos").click()
        see("Lo que elijas se añade")
        tap("Añadir Caña")
        tap("Añadir a la comanda")
        toast_has("Comanda actualizada")
        # la caña de antes ya está servida: la nueva va en una línea aparte (solo se suman las que siguen en «Pedido»)
        see("2 × Caña")
        see("1 × Caña")
        shot("03-mesa")

        step("facturar plato a plato: 2 cañas en una factura")
        page.get_by_role("link", name="Elegir platos para facturar").click()
        tap("Añadir Caña")
        tap("Añadir Caña")
        expect(page.locator(".action-bar .total")).to_have_text(re.compile(r"5,00"))
        shot("04-facturar")
        tap("Emitir factura")
        see("Pendiente de cobro")
        see("2 × Caña")

        step("cobrar con efectivo: la mesa sigue ocupada y el plato muestra lo cobrado")
        page.get_by_label("Efectivo").check()
        tap("Cobrar")
        toast_has("Factura cobrada")
        see("Ocupada")
        see("2 cobrados")

        step("facturar todo lo que falta y anular esa factura")
        tap("Facturar todo")
        see("Pendiente de cobro")
        tap("Anular factura")
        confirm("Anular factura")
        toast_has("Factura anulada")
        see("Ocupada")

        step("facturar todo otra vez y cobrar con tarjeta: la mesa queda libre")
        tap("Facturar todo")
        page.get_by_label("Tarjeta").check()
        tap("Cobrar")
        toast_has("Factura cobrada")
        see("Libre")
        expect(page.get_by_text("No hay platos sin cobrar")).to_be_visible()

        step("cobros: historial con pagadas y la anulada conservada")
        page.goto(BASE + "/restaurante/#/u/1/r/1/cobros")
        see("Pagada con Efectivo")
        see("Pagada con Tarjeta")
        expect(page.get_by_text("Anulada").first).to_be_visible()
        shot("05-cobros")

        step("mesas: eliminar una mesa libre (se archiva)")
        page.goto(BASE + "/restaurante/#/u/1/r/1/mesas")
        expect(page.get_by_role("heading", name="Nueva mesa")).to_be_visible()
        form("Nueva mesa").get_by_label("Nombre").fill("Mesa 2")
        tap("Añadir mesa")
        toast_has("Mesa añadida")
        page.get_by_role("link", name="Editar Mesa 2").click()
        tap("Eliminar mesa")
        confirm("Eliminar mesa")
        toast_has("Mesa eliminada")
        expect(page.get_by_role("link", name="Mesa 2")).to_have_count(0)

        step("mesas: una mesa ocupada no se puede eliminar")
        page.get_by_role("link", name="Mesa 1").first.click()
        page.get_by_role("link", name="Nueva comanda").click()
        tap("Añadir Caña")
        tap("Crear comanda")
        toast_has("Comanda creada")
        page.goto(BASE + "/restaurante/#/u/1/r/1/mesa/1/editar")
        see("No se puede eliminar mientras esté ocupada")
        expect(page.get_by_role("button", name="Eliminar mesa")).to_be_disabled()

        step("cocina: los platos pasan por «Empezar», «Listo» y «Servido» y salen de la pantalla")
        page.goto(BASE + "/restaurante/#/u/1/r/1/cocina")
        expect(page.get_by_role("heading", name=re.compile("Por empezar"))).to_be_visible()
        see("1 × Caña")
        tap("Empezar: Caña")
        expect(page.get_by_role("heading", name="En preparación (1)")).to_be_visible()
        shot("01c-cocina")
        for label in ("Empezar", "Listo", "Servido"):  # el resto de platos pendientes, hasta que no quede ninguno
            while page.get_by_role("button", name=re.compile(rf"^{label}: ")).count():
                page.get_by_role("button", name=re.compile(rf"^{label}: ")).first.click()
                page.wait_for_timeout(400)
        see("No hay nada que preparar ahora")

        step("comanda: cancelar la comanda (queda anotada, la mesa se libera)")
        page.goto(BASE + "/restaurante/#/u/1/r/1/mesa/1")
        tap("Cancelar", exact=True)
        confirm("Cancelar comanda")
        toast_has("Comanda cancelada")
        see("Libre")

        # ---------- Equipo y permisos ----------
        step("equipo: crear a Pablo, invitarle como camarero y que acepte desde «Invitaciones para ti»")
        page.goto(BASE + "/restaurante/#/")
        form("Nuevo usuario").get_by_label("Nombre de usuario").fill("Pablo")
        form("Nuevo usuario").get_by_label("Email (opcional)").fill("pablo@ejemplo.com")
        tap("Crear usuario")
        toast_has("Usuario creado")
        page.goto(BASE + "/restaurante/#/u/1/r/1/equipo")
        expect(page.get_by_role("heading", name="Invitar a alguien")).to_be_visible()
        form("Invitar a alguien").get_by_label("Email").fill("pablo@ejemplo.com")
        form("Invitar a alguien").get_by_label("Rol").select_option(label="Camarero")
        tap("Crear invitación")
        toast_has("Invitación creada")
        expect(page.get_by_label("Enlace de la invitación")).to_have_value(re.compile(r"#/invitacion/"))
        see("Invitaciones pendientes")
        shot("01d-equipo")
        page.goto(BASE + "/restaurante/#/u/2")
        see("Invitaciones para ti")
        tap("Aceptar la invitación a La Paella")
        toast_has("Ahora trabajas en La Paella")
        expect(page.get_by_role("link", name="La Paella")).to_be_visible()

        step("permisos: el camarero solo ve lo suyo, pero toma comandas y edita las suyas")
        page.get_by_role("link", name="La Paella").click()
        see("Tu rol aquí: Camarero")
        for name in ("Mesas", "Cocina", "Menú"):
            expect(page.get_by_role("link", name=name, exact=True)).to_be_visible()
        for name in ("Reservas", "Cobros", "Equipo"):
            expect(page.get_by_role("link", name=name, exact=True)).to_have_count(0)
        expect(page.get_by_role("heading", name="Nueva mesa")).to_have_count(0)
        page.get_by_role("link", name="Menú", exact=True).click()
        expect(page.get_by_role("heading", name="Carta").or_(page.get_by_text("Caña").first)).to_be_visible()
        expect(page.get_by_role("heading", name="Nuevo plato")).to_have_count(0)
        page.get_by_role("link", name="Mesas", exact=True).click()
        page.get_by_role("link", name="Mesa 1").first.click()
        page.get_by_role("link", name="Nueva comanda").click()
        tap("Añadir Caña")
        tap("Crear comanda")
        toast_has("Comanda creada")
        expect(page.get_by_role("link", name="Añadir platos")).to_have_count(1)  # solo la suya
        expect(page.get_by_role("button", name="Cancelar", exact=True)).to_have_count(0)
        shot("01e-camarero")

        step("equipo: invitar por enlace a Carla (cocinera) y aceptar desde el enlace")
        page.goto(BASE + "/restaurante/#/")
        form("Nuevo usuario").get_by_label("Nombre de usuario").fill("Carla")
        form("Nuevo usuario").get_by_label("Email (opcional)").fill("carla@ejemplo.com")
        tap("Crear usuario")
        toast_has("Usuario creado")
        page.goto(BASE + "/restaurante/#/u/1/r/1/equipo")
        expect(page.get_by_role("heading", name="Invitar a alguien")).to_be_visible()
        form("Invitar a alguien").get_by_label("Email").fill("carla@ejemplo.com")
        form("Invitar a alguien").get_by_label("Rol").select_option(label="Cocinero")
        tap("Crear invitación")
        toast_has("Invitación creada")
        link = page.get_by_label("Enlace de la invitación").input_value()
        page.goto(link)
        see("Ana te invita a trabajar aquí como")
        page.get_by_label("Cuenta").select_option(label="Carla")
        tap("Aceptar", exact=True)
        toast_has("Invitación aceptada")
        page.get_by_role("link", name="La Paella").click()
        see("Tu rol aquí: Cocinero")
        expect(page.get_by_role("link", name="Mesas", exact=True)).to_have_count(0)
        expect(page.get_by_role("heading", name=re.compile("Por empezar"))).to_be_visible()  # su pestaña es la cocina
        see("1 × Caña")
        shot("01f-cocinero")

        step("equipo: cambiar el rol de Pablo a encargado; el encargado no puede tocar a la propietaria")
        page.goto(BASE + "/restaurante/#/u/1/r/1/equipo")
        page.get_by_label("Rol de Pablo").select_option(label="Encargado")
        toast_has("Rol cambiado")
        page.goto(BASE + "/restaurante/#/u/2/r/1")
        see("Tu rol aquí: Encargado")
        page.get_by_role("link", name="Equipo", exact=True).click()
        expect(page.get_by_role("heading", name="Invitar a alguien")).to_be_visible()
        expect(page.get_by_label("Rol de Ana")).to_have_count(0)
        expect(page.get_by_label("Rol de Carla")).to_have_count(1)

        # ---------- App de clientes ----------
        step("clientes: crear cliente, ver el menú con «Agotado» y reservar una mesa")
        page.goto(BASE + "/cliente/")
        page.get_by_label("Nombre").fill("Luis")
        tap("Crear cliente")
        expect(page.get_by_role("link", name="La Paella")).to_be_visible()
        page.get_by_role("link", name="La Paella").click()
        expect(page.get_by_role("button", name="Reservar").first).to_be_visible()
        see("Terraza")  # las mesas, agrupadas por zona
        page.get_by_role("link", name="Menú").click()
        see("Paella")
        see("Desayunos")  # la carta, por secciones (el horario de esa categoría la enseña a cualquier hora)
        see("Agotado")
        page.get_by_role("link", name="Mesas").click()
        page.get_by_role("button", name="Reservar").first.click()
        toast_has("Reserva confirmada")
        page.goto(BASE + "/cliente/#/c/1/reservas")
        see("Mesa 1")
        shot("06-cliente-reservas")

        step("restaurante: la reserva aparece en el libro y se cancela desde ahí")
        page.goto(BASE + "/restaurante/#/u/1/r/1/reservas")
        # la reserva es de hoy o de mañana; se busca el día de la reserva
        day = api("/api/customers/1/reservations")[0]["date"]
        page.locator("input[type=date]").fill(day)
        see("Cliente: Luis")
        tap("Cancelar la reserva de Luis")
        confirm("Cancelar reserva")
        toast_has("Reserva cancelada")
        see("No hay reservas ese día")

        step("clientes: la reserva cancelada ya no aparece en Mis reservas")
        page.goto(BASE + "/cliente/#/c/1/reservas")
        see("No tienes reservas próximas")

        step("usuarios: el único propietario no puede eliminar su cuenta")
        page.goto(BASE + "/restaurante/#/u/1/editar")
        tap("Eliminar cuenta")
        confirm("Eliminar cuenta")
        toast_has("único propietario")
        browser.close()
finally:
    server.kill()

if errors:
    print("ERRORES EN EL NAVEGADOR:")
    print("\n".join("  " + e for e in errors))
    sys.exit(1)
print(f"OK: {steps} pasos sin errores de JavaScript")
