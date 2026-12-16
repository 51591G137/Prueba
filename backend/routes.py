"""Registro de todos los módulos. Para añadir uno nuevo: crea su routes.py y añádelo aquí."""


def register_blueprints(app):
    from .access.routes import bp as access
    from .billing.routes import bp as billing
    from .categories.routes import bp as categories
    from .customers.routes import bp as customers
    from .facilities.routes import bp as facilities
    from .kitchen.routes import bp as kitchen
    from .menu.routes import bp as menu
    from .orders.routes import bp as orders
    from .pages import bp as pages
    from .payments.routes import bp as payments
    from .reservations.routes import bp as reservations
    from .restaurants.routes import bp as restaurants
    from .tables.routes import bp as tables
    from .users.routes import bp as users

    for blueprint in (
        pages, users, customers, restaurants, access, tables, facilities, menu, categories, payments, orders, kitchen,
        billing, reservations,
    ):
        app.register_blueprint(blueprint)
