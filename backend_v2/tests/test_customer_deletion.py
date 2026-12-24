from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from src.core.database import Base, get_db
from src.core.exceptions import custom_http_exception_handler
from src.core.models import Carton, Customer, Product
from src.features.auth.dependencies import require_admin
from src.features.customer.router import router


def test_delete_customer_blocks_linked_products(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'customer-deletion.db'}")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        packed = Customer(code="PACKED", name="Packed customer")
        unpacked = Customer(code="UNPACKED", name="Unpacked customer")
        empty = Customer(code="EMPTY", name="Empty customer")
        packed_product = Product(customer=packed)
        unpacked_product = Product(customer=unpacked)
        carton = Carton(carton_sn="TEST-CARTON", status="SUCCESS", product=packed_product)
        db.add_all([carton, unpacked_product, empty])
        db.commit()
        empty_id, carton_id, packed_product_id = empty.id, carton.id, packed_product.id
        linked_records = [(packed.id, packed_product.id), (unpacked.id, unpacked_product.id)]

    def test_db():
        with Session(engine) as db:
            yield db

    app = FastAPI()
    app.add_exception_handler(HTTPException, custom_http_exception_handler)
    app.include_router(router, prefix="/api/v1")
    app.dependency_overrides[get_db] = test_db
    app.dependency_overrides[require_admin] = lambda: None

    with TestClient(app) as client:
        for customer_id, _ in linked_records:
            response = client.delete(f"/api/v1/customers/{customer_id}")
            assert response.status_code == 409
            assert response.json() == {
                "error": "Không thể xóa khách hàng vì đã có sản phẩm liên kết.",
                "code": "CONFLICT",
            }
        assert client.delete(f"/api/v1/customers/{empty_id}").status_code == 200
        assert client.delete(f"/api/v1/customers/{empty_id}").status_code == 404

    with Session(engine) as db:
        for customer_id, product_id in linked_records:
            assert db.get(Customer, customer_id) is not None
            assert db.get(Product, product_id).customer_id == customer_id
        assert db.get(Carton, carton_id).product_id == packed_product_id
        assert db.get(Customer, empty_id) is None
    engine.dispose()
