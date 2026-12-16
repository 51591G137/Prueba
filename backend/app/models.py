"""Import all ORM models so SQLAlchemy metadata and Alembic see all 20 V3 tables."""

from app.access.models import Invitation, Membership, Privilege, PrivilegeRole, Role  # noqa: F401
from app.billing.models import Bill, BillItem  # noqa: F401
from app.customers.models import Customer  # noqa: F401
from app.menu.models import Category, Item, ItemCategory, MenuSchedule  # noqa: F401
from app.orders.models import Order, OrderItem  # noqa: F401
from app.payments.models import PaymentMethod  # noqa: F401
from app.reservations.models import Reservation  # noqa: F401
from app.restaurants.models import Restaurant  # noqa: F401
from app.tables.models import Facility, RestaurantTable  # noqa: F401
from app.users.models import User  # noqa: F401
