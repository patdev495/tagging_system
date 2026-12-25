from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from types import SimpleNamespace
from xml.etree import ElementTree

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from main import app
from src.core.database import Base, get_db
from src.core.database_migrations import seed_erro_data
from src.core.models import Customer, Product, ProductInternalFactoryPartNumber
from src.features.auth.service import seed_default_users
from src.features.carton import service as carton_service
from src.features.job_order import service as job_order_service
from src.features.print import bartender_com
from src.features.product import service as product_service


class PrintClock(datetime):
    current = datetime(2026, 11, 19, 10)

    @classmethod
    def now(cls, tz=None):
        return cls.current


@pytest.fixture
def db_factory(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'test.db'}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine)
    with session_factory() as db:
        seed_default_users(db)
        customer = Customer(code="ERRO", name="Erro")
        db.add(customer)
        db.flush()
        for suffix, qty in (("0001H", 1000), ("0005H", 20)):
            db.add(Product(
                customer_id=customer.id, item_name=f"2M21-00508-{suffix}", packed_qty=qty,
                packing_mode="weight_scale", template_type="erro_06", carton_id_prefix="K",
                upc="852582006785", mfr_pn="NYS5998", revision="B", product_desc="CAT5E CABLE",
                target_weight=5, min_weight=4.9, max_weight=5.1,
            ))
        db.commit()
    yield session_factory
    engine.dispose()


@pytest.fixture
def client(monkeypatch, db_factory):
    def test_db():
        with db_factory() as db:
            yield db

    monkeypatch.setitem(app.dependency_overrides, get_db, test_db)
    monkeypatch.setattr(PrintClock, "current", datetime(2026, 11, 19, 10))
    monkeypatch.setattr(carton_service, "datetime", PrintClock)
    monkeypatch.setattr(product_service, "datetime", PrintClock)
    return TestClient(app)


def pack(client, product_id):
    response = client.post("/api/v1/cartons/weigh-pack", json={
        "product_id": product_id, "weight": 5, "po_number": "4502704870", "job_order": f"JO-{product_id}",
    })
    assert response.status_code == 200, response.text
    return response.json()


def fields(carton):
    xml = ElementTree.fromstring(carton["btxml"])
    return {node.attrib["Name"]: node.findtext("Value") for node in xml.findall(".//NamedSubString")}


def test_each_product_has_its_own_annual_sequence_and_shared_label(client):
    first = pack(client, 1)
    other = pack(client, 2)
    assert first["carton_sn"] == other["carton_sn"] == "K6BK0001"
    assert fields(first) == {
        "UPC": "852582006785", "SKU": "2M21-00508-0001H", "CartonID": "K6BK0001",
        "SupplierPN": "NYS5998", "PO": "4502704870", "Date": "261119", "QTY": "1000",
        "Rev": "B", "SKUDescription": "CAT5E CABLE",
    }
    assert fields(other)["SKU"] == "2M21-00508-0005H"
    assert fields(other)["QTY"] == "20"
    assert "erro_06.btw</Format>" in first["btxml"] and "erro_06.btw</Format>" in other["btxml"]

    PrintClock.current = datetime(2026, 11, 20, 10)
    preview = client.get("/api/v1/products/1/next-sn")
    assert preview.status_code == 200, preview.text
    assert "K6BM0002" in preview.json().values()
    assert pack(client, 1)["carton_sn"] == "K6BM0002"

    PrintClock.current = datetime(2027, 1, 1, 10)
    assert pack(client, 1)["carton_sn"] == "K7110001"


def test_catalog_and_job_order_keep_products_distinct_with_the_same_upc(client, monkeypatch, db_factory):
    with db_factory() as db:
        seed_erro_data(db)
        seed_erro_data(db)

    response = client.get("/api/v1/products", params={"customer_code": "ERRO"})
    assert response.status_code == 200, response.text
    products = {p["item_name"]: p for p in response.json() if p["template_type"] == "erro_06"}
    assert {sku: product["packed_qty"] for sku, product in products.items()} == {
        "2M21-00508-0001H": 1000, "2M21-00508-0002H": 190,
        "2M21-00508-0003H": 50, "2M21-00508-0005H": 20,
    }
    product = products["2M21-00508-0003H"]
    assert product["template_path"].endswith("erro_06.btw")
    with db_factory() as db:
        db.add(ProductInternalFactoryPartNumber(
            product_id=product["id"], customer_id=product["customer_id"],
            internal_factory_part_number="FACTORY-TEST-0003H", source_drawing_code="PD027504 REV A",
        ))
        db.commit()
    monkeypatch.setattr(job_order_service, "get_job_order_from_erp", lambda *_: {
        "job_order": "100003", "product_code": "FACTORY-TEST-0003H",
        "customer_ref": "2M21-00508-0003H", "quantity": 150,
    })
    resolved = client.get("/api/v1/job-orders/resolve-erro-job-order", params={"job_order": "100003"})
    assert resolved.status_code == 200, resolved.text
    assert resolved.json()["product"]["id"] == product["id"]
    assert resolved.json()["planned_cartons"] == 3


def test_shared_factory_part_number_requires_the_exact_erp_customer_item(client, monkeypatch, db_factory):
    with db_factory() as db:
        seed_erro_data(db)
    job = {"job_order": "100002", "product_code": "1LAX0091C2U006MAAP", "quantity": 950}
    monkeypatch.setattr(job_order_service, "get_job_order_from_erp", lambda *_: job)
    route = "/api/v1/job-orders/resolve-erro-job-order"
    for suffix, quantity in (("0002H", 190), ("0003H", 50)):
        job["customer_ref"] = f"2M21-00508-{suffix}"
        resolved = client.get(route, params={"job_order": "100002"})
        assert resolved.status_code == 200, resolved.text
        assert resolved.json()["product"]["template_type"] == "erro_06"
        assert resolved.json()["product"]["item_name"] == job["customer_ref"]
        assert resolved.json()["product"]["packed_qty"] == quantity
    for unknown in ("", "2M21-00508-0005H"):
        job["customer_ref"] = unknown
        assert client.get(route, params={"job_order": "100002"}).status_code == 409
    manual = client.get("/api/v1/products/resolve-internal-factory-part-number", params={"value": job["product_code"]})
    assert manual.status_code == 409


def test_admin_and_history_disambiguate_same_carton_id_by_product(client):
    original = pack(client, 1)
    token = client.post("/api/v1/auth/login", json={"username": "admin", "password": "admin123"}).json()["access_token"]
    auth = {"Authorization": f"Bearer {token}"}
    payload = {"product_id": 2, "sequence": 1, "reason": "Test", "weight": 5, "job_order": "JO-2", "po_number": "4503709472"}
    created = client.post("/api/v1/cartons/admin-create", json=payload, headers=auth)
    assert created.status_code == 200, created.text
    other = created.json()
    assert other["carton_sn"] == original["carton_sn"] == "K6BK0001"
    assert fields(other)["QTY"] == "20"

    PrintClock.current = datetime(2026, 11, 20, 10)
    assert client.post("/api/v1/cartons/admin-create", json=payload, headers=auth).status_code == 409
    reprint = client.post(f"/api/v1/print/carton/{other['id']}/reprint", headers=auth)
    assert reprint.status_code == 200, reprint.text
    assert fields(reprint.json()) == fields(other)

    search = {"carton_sn": "K6BK0001"}
    assert client.get("/api/v1/cartons/search", params=search).status_code == 409
    for carton, count in ((original, 0), (other, 1)):
        found = client.get("/api/v1/cartons/search", params={**search, "product_id": carton["product_id"]})
        assert found.json()["id"] == carton["id"]
        assert found.json()["reprint_count"] == count
    history = client.get("/api/v1/cartons", params={"search": "K6BK0001"}).json()["items"]
    assert {row["id"]: row["reprint_count"] for row in history if not row["is_reprint"]} == {
        original["id"]: 0, other["id"]: 1,
    }


def test_multiple_stations_allocate_distinct_ids_for_the_same_product(client):
    with ThreadPoolExecutor(max_workers=8) as workers:
        cartons = list(workers.map(lambda _: pack(client, 1), range(8)))
    assert {carton["carton_sn"] for carton in cartons} == {
        f"K6BK000{sequence}" for sequence in range(1, 9)
    }


def test_admin_sets_weight_limits_before_station_can_allocate_a_carton(client, db_factory):
    with db_factory() as db:
        seed_erro_data(db)
    products = client.get("/api/v1/products", params={"search": "2M21-00508-0002H"}).json()
    product_id = next(p["id"] for p in products if p["template_type"] == "erro_06")
    payload = {"product_id": product_id, "weight": 5, "po_number": "4502431431"}
    assert client.post("/api/v1/cartons/weigh-pack", json=payload).status_code == 400

    token = client.post("/api/v1/auth/login", json={"username": "admin", "password": "admin123"}).json()["access_token"]
    configured = client.put(f"/api/v1/products/{product_id}", headers={"Authorization": f"Bearer {token}"}, json={
        "target_weight": 5, "min_weight": 4.9, "max_weight": 5.1,
    })
    assert configured.status_code == 200, configured.text
    assert client.post("/api/v1/cartons/weigh-pack", json={**payload, "po_number": ""}).status_code == 400
    assert client.post("/api/v1/cartons/weigh-pack", json={**payload, "weight": 4.8}).status_code == 400
    assert pack(client, product_id)["carton_sn"] == "H6BK0001"


@pytest.mark.parametrize("path", ["weigh-pack", "admin-create"])
@pytest.mark.parametrize("qty", [0, None])
def test_missing_erro_06_label_fields_do_not_consume_a_carton_sn(client, db_factory, path, qty):
    with db_factory() as db:
        product = db.get(Product, 1)
        product.mfr_pn = "  "
        product.packed_qty = qty
        db.commit()

    token = client.post("/api/v1/auth/login", json={"username": "admin", "password": "admin123"}).json()["access_token"]
    auth = {"Authorization": f"Bearer {token}"}
    request = {
        "product_id": 1, "weight": 5, "job_order": "JO-1", "po_number": "PO-123",
        "sequence": 1, "reason": "Test",
    }
    response = client.post(f"/api/v1/cartons/{path}", json=request, headers=auth)
    assert response.status_code == 400, response.text
    assert "Supplier P/N" in response.json()["error"]
    assert "QTY" in response.json()["error"]
    assert client.get("/api/v1/products/1/next-sn").json()["next_sn"] == "K6BK0001"
    assert client.get("/api/v1/cartons", params={"product_id": 1}, headers=auth).json()["total"] == 0


@pytest.mark.parametrize("path", ["weigh-pack", "admin-create"])
@pytest.mark.parametrize("inverted_limits", [True, False])
def test_invalid_erro_06_weight_does_not_consume_a_carton_sn(client, db_factory, path, inverted_limits):
    if inverted_limits:
        with db_factory() as db:
            product = db.get(Product, 1)
            product.min_weight, product.max_weight = 6, 4
            db.commit()

    token = client.post("/api/v1/auth/login", json={"username": "admin", "password": "admin123"}).json()["access_token"]
    auth = {"Authorization": f"Bearer {token}"}
    request = {
        "product_id": 1, "weight": 5 if inverted_limits else "NaN", "job_order": "JO-1",
        "po_number": "PO-123", "sequence": 1, "reason": "Test",
    }
    response = client.post(f"/api/v1/cartons/{path}", json=request, headers=auth)
    assert response.status_code == 400, response.text
    expected = "cấu hình khoảng dung sai" if inverted_limits else "Trọng lượng"
    assert expected in response.json()["error"]
    assert client.get("/api/v1/products/1/next-sn").json()["next_sn"] == "K6BK0001"
    assert client.get("/api/v1/cartons", params={"product_id": 1}, headers=auth).json()["total"] == 0


def test_erro_06_reprint_uses_saved_label_after_product_changes(client):
    token = client.post("/api/v1/auth/login", json={"username": "admin", "password": "admin123"}).json()["access_token"]
    auth = {"Authorization": f"Bearer {token}"}
    create = client.post("/api/v1/cartons/weigh-pack", json={
        "product_id": 1, "weight": 5, "job_order": "JO-1", "po_number": "  PO&A<42  ",
    })
    assert create.status_code == 200, create.text
    original = create.json()
    assert original["po_number"] == "PO&A<42"
    assert fields(original) == {
        "UPC": "852582006785", "SKU": "2M21-00508-0001H", "CartonID": "K6BK0001",
        "SupplierPN": "NYS5998", "PO": "PO&A<42", "Date": "261119", "QTY": "1000",
        "Rev": "B", "SKUDescription": "CAT5E CABLE",
    }

    updated = client.put("/api/v1/products/1", json={"packed_qty": 800, "revision": "C"}, headers=auth)
    assert updated.status_code == 200, updated.text
    PrintClock.current = datetime(2026, 11, 20, 10)
    reprint = client.post(
        f"/api/v1/print/carton/{original['id']}/reprint", params={"printer_name": "QA Printer"}, headers=auth,
    )
    assert reprint.status_code == 200, reprint.text
    assert fields(reprint.json()) == fields(original)
    assert ElementTree.fromstring(reprint.json()["btxml"]).findtext(".//Printer") == "QA Printer"


def test_backend_bar_tender_reads_current_and_legacy_erro_06_quantities(client, monkeypatch, tmp_path):
    original = pack(client, 1)
    template = tmp_path / "erro_06.btw"
    template.touch()
    xml = ElementTree.fromstring(original["btxml"])
    xml.find(".//Format").text = str(template)
    qty = xml.find(".//NamedSubString[@Name='QTY']")
    printed = []
    values = {}
    document = SimpleNamespace(
        PrintSetup=SimpleNamespace(Printer=""),
        SetNamedSubStringValue=values.__setitem__,
        PrintOut=lambda *_: printed.append(values.copy()),
        Close=lambda *_: None,
    )
    engine = bartender_com.bt_com_app
    monkeypatch.setattr(bartender_com, "HAS_WINDOWS_DEPS", True)
    monkeypatch.setattr(
        bartender_com, "pythoncom", SimpleNamespace(CoInitialize=lambda: None, CoUninitialize=lambda: None),
        raising=False,
    )
    monkeypatch.setattr(engine, "is_initialized", True)
    monkeypatch.setattr(engine, "bt_app", SimpleNamespace(Formats=SimpleNamespace(Open=lambda *_: document)))

    qty.set("Name", "Qty")
    assert engine.print_xml(ElementTree.tostring(xml, encoding="unicode"), printer_name_override="QA Printer")["success"]
    canonical = ElementTree.SubElement(xml.find(".//Print"), "NamedSubString", {"Name": "QTY"})
    ElementTree.SubElement(canonical, "Value").text = "250"
    assert engine.print_xml(ElementTree.tostring(xml, encoding="unicode"), printer_name_override="QA Printer")["success"]
    assert printed == [fields(original), {**fields(original), "QTY": "250"}]

    xml.find(".//NamedSubString[@Name='CartonID']/Value").text = " "
    failed = engine.print_xml(ElementTree.tostring(xml, encoding="unicode"), printer_name_override="QA Printer")
    assert failed["success"] is False
    assert "CartonID" in failed["message"]
    assert len(printed) == 2
