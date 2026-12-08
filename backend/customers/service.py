from ..core.extensions import db
from ..core.queries import active
from ..core.utils import utcnow
from ..core.validation import text_field
from ..reservations.service import cancel_future_for_customer
from .models import Customer

DELETED_NAME = "Cliente eliminado"


def customer_json(customer):
    return {"id": customer.id, "name": customer.name}


def list_customers():
    return active(Customer).order_by(Customer.id).all()


def create_customer(data):
    customer = Customer(name=text_field(data, "name", "El nombre", 80))
    db.session.add(customer)
    db.session.commit()
    return customer


def anonymize_customer(customer):
    """Eliminar un perfil de cliente: se anonimiza el nombre y se conserva la fila, para que reservas, comandas
    y facturas antiguas sigan siendo coherentes. Darse de alta otra vez crea un perfil nuevo con ID nuevo.
    Sus reservas futuras se cancelan. No confirma: lo hace quien llama."""
    cancel_future_for_customer(customer)
    customer.name = DELETED_NAME
    customer.deleted_at = utcnow()


def delete_customer(customer):
    anonymize_customer(customer)
    db.session.commit()
