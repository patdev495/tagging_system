import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from src.core.models import Base, Customer, Product
from src.features.product import schemas, service


@pytest.fixture
def db():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        yield session
    engine.dispose()


@pytest.mark.parametrize(
    ("code", "requested_mode", "expected_mode"),
    [
        ("UI", "weight_scale", "item_scan"),
        ("ERRO", "item_scan", "weight_scale"),
        ("OTHER", "weight_scale", "weight_scale"),
    ],
)
def test_create_and_update_use_the_customers_packing_mode(db, code, requested_mode, expected_mode):
    customer = Customer(code=code, name=code)
    db.add(customer)
    db.commit()

    product = service.create_product(db, schemas.ProductCreate(
        customer_id=customer.id, item_name="TEST", packed_qty=10, packing_mode=requested_mode,
    ))
    assert product.packing_mode == expected_mode

    # Existing rows can still have a mode saved by the old form.
    product.packing_mode = requested_mode
    db.commit()
    updated = service.update_product(db, product.id, schemas.ProductUpdate(packed_qty=20))
    assert updated.packing_mode == expected_mode


def test_update_derives_mode_from_the_new_customer(db):
    ui = Customer(code="UI", name="UI")
    erro = Customer(code="ERRO", name="Erro")
    product = Product(customer=ui, item_name="TEST", packed_qty=10, packing_mode="item_scan")
    db.add_all([product, erro])
    db.commit()

    updated = service.update_product(db, product.id, schemas.ProductUpdate(customer_id=erro.id))
    assert updated.packing_mode == "weight_scale"
