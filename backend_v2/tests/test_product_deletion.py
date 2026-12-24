import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from src.core.database import Base, get_db
from src.core.models import Carton, Product
from src.features.auth.dependencies import require_admin
from src.features.product.router import router


@pytest.fixture
def db():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(connection, _):
        connection.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(engine)
    with Session(engine) as session:
        yield session
    engine.dispose()


def test_delete_product_rejects_carton_history(db):
    packed_product = Product(item_name="Packed product")
    unused_product = Product(item_name="Unused product")
    carton = Carton(carton_sn="TEST-CARTON", status="SUCCESS", product=packed_product)
    db.add_all([carton, unused_product])
    db.commit()
    packed_id, unused_id, carton_id = packed_product.id, unused_product.id, carton.id

    app = FastAPI()
    app.include_router(router, prefix="/api/v1")
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[require_admin] = lambda: None

    with TestClient(app) as client:
        blocked = client.delete(f"/api/v1/products/{packed_id}")
        assert blocked.status_code == 409
        assert blocked.json()["detail"] == "Không thể xóa sản phẩm vì đã có lịch sử đóng thùng."
        assert client.delete(f"/api/v1/products/{unused_id}").status_code == 200
        assert client.delete(f"/api/v1/products/{unused_id}").status_code == 404

    db.expire_all()
    assert db.get(Product, packed_id) is not None
    assert db.get(Carton, carton_id).product_id == packed_id
    assert db.get(Product, unused_id) is None


def test_orm_delete_cannot_unlink_loaded_cartons(db):
    product = Product(item_name="Packed product")
    carton = Carton(carton_sn="TEST-CARTON", product=product)
    db.add(carton)
    db.commit()
    carton_id, product_id = carton.id, product.id
    assert product.cartons == [carton]

    db.delete(product)
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()

    assert db.get(Carton, carton_id).product_id == product_id
