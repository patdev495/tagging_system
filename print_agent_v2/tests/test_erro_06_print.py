from types import SimpleNamespace
from xml.sax.saxutils import escape

import pytest
from httpx import ASGITransport, AsyncClient

import agent
import bartender_com


@pytest.mark.asyncio
async def test_erro_06_prints_named_sources_and_rejects_incomplete_jobs(monkeypatch, tmp_path):
    template = tmp_path / "erro_06.btw"
    template.touch()
    fields = {
        "UPC": "852582006785", "SKU": "2M21-00508-0001H", "CartonID": "K6BK0001",
        "SupplierPN": "NYS5998", "PO": "PO&A<42", "Date": "261119", "QTY": "1000",
        "Rev": "B", "SKUDescription": "CAT5E CABLE",
    }

    class BarTenderDocument:
        def __init__(self):
            self.values = {}
            self.sources = set(fields)
            self.PrintSetup = SimpleNamespace(Printer="")
            self.printed = []

        def SetNamedSubStringValue(self, name, value):
            if name not in self.sources:
                raise RuntimeError(f"Named Data Source {name} unavailable")
            self.values[name] = value

        def PrintOut(self, *_):
            self.printed.append(self.values.copy())

        def Close(self, *_):
            pass

    document = BarTenderDocument()
    monkeypatch.setattr(bartender_com, "HAS_WINDOWS_DEPS", True)
    monkeypatch.setattr(bartender_com, "pythoncom", SimpleNamespace(CoInitialize=lambda: None, CoUninitialize=lambda: None), raising=False)
    monkeypatch.setattr(agent.bt_com_app, "is_initialized", True)
    monkeypatch.setattr(agent.bt_com_app, "bt_app", SimpleNamespace(Formats=SimpleNamespace(Open=lambda *_: document)))

    def request_xml(values):
        parts = "".join(
            f'<NamedSubString Name="{name}"><Value>{escape(value)}</Value></NamedSubString>'
            for name, value in values.items()
        )
        return {"xml_content": f"<XMLScript><Command><Print><Format>{template}</Format>{parts}</Print></Command></XMLScript>", "printer_name": "Test printer"}

    async with AsyncClient(transport=ASGITransport(app=agent.app), base_url="http://test") as client:
        result = await client.post("/print", json=request_xml(fields))
        assert result.json()["type"] == "print"

        saved_btxml = {("Qty" if key == "QTY" else key): value for key, value in fields.items()}
        result = await client.post("/print", json=request_xml(saved_btxml))
        assert result.json()["type"] == "print"

        result = await client.post("/print", json=request_xml({**fields, "Qty": "20"}))
        assert result.json()["type"] == "print"

        incomplete = await client.post("/print", json=request_xml({k: v for k, v in fields.items() if k != "CartonID"}))
        assert incomplete.status_code == 500

        document.sources.remove("CartonID")
        invalid_template = await client.post("/print", json=request_xml(fields))
        assert invalid_template.status_code == 500

    assert document.printed == [fields, fields, fields]
