from base64 import b64decode
from pathlib import Path
from types import SimpleNamespace
from xml.etree import ElementTree as ET

import pytest
from httpx import ASGITransport, AsyncClient

import agent
import bartender_com


@pytest.mark.asyncio
async def test_erro_06_prints_the_updated_label_and_rejects_incomplete_jobs(monkeypatch):
    template = Path(__file__).resolve().parents[2] / "templates" / "erro" / "erro_06.btw"
    assert template.is_file()

    class BarTenderDocument:
        def __init__(self):
            self.values = {}
            self.Objects = self
            self.PrintSetup = SimpleNamespace(Printer="")
            self.printed = []

        def SetNamedSubStringValue(self, *_):
            raise RuntimeError("Named Data Source unavailable")

        def ImportDataSourceValuesFromXML(self, xml):
            self.values = {
                obj.attrib["Name"]: b64decode(obj.findtext(".//Value")).decode("utf-16le")
                for obj in ET.fromstring(xml).findall(".//Object")
            }
            self.values["文本 8"] = "Carton ID:" + self.values["文本 8"]
            return True

        def Find(self, name):
            return SimpleNamespace(Value=self.values[name])

        def PrintOut(self, *_):
            self.printed.append(self.values.copy())

        def Close(self, *_):
            pass

    document = BarTenderDocument()
    monkeypatch.setattr(bartender_com, "HAS_WINDOWS_DEPS", True)
    monkeypatch.setattr(bartender_com, "pythoncom", SimpleNamespace(CoInitialize=lambda: None, CoUninitialize=lambda: None), raising=False)
    monkeypatch.setattr(agent.bt_com_app, "is_initialized", True)
    monkeypatch.setattr(agent.bt_com_app, "bt_app", SimpleNamespace(Formats=SimpleNamespace(Open=lambda *_: document)))

    fields = {
        "UPC": "852582006785", "SKU": "2M21-00508-0005H", "CartonID": "K6BK0001",
        "SupplierPN": "NYS5998", "PO": "4503709472", "Date": "261119", "Qty": "20",
        "Rev": "B", "SKUDescription": "CAT5E CABLE",
    }

    def request_xml(values):
        parts = "".join(f'<NamedSubString Name="{name}"><Value>{value}</Value></NamedSubString>' for name, value in values.items())
        return {"xml_content": f"<XMLScript><Command><Print><Format>{template}</Format>{parts}</Print></Command></XMLScript>", "printer_name": "Test printer"}

    async with AsyncClient(transport=ASGITransport(app=agent.app), base_url="http://test") as client:
        result = await client.post("/print", json=request_xml(fields))
        assert result.json()["type"] == "print"
        incomplete = await client.post("/print", json=request_xml({k: v for k, v in fields.items() if k != "CartonID"}))
        assert incomplete.status_code == 500

    assert len(document.printed) == 1
    assert document.printed[0]["条形码 5"] == "K6BK0001"
    assert document.printed[0]["文本 8"] == "Carton ID:K6BK0001"
    assert document.printed[0]["条形码 2"] == "2M21-00508-0005H"
    assert document.printed[0]["条形码 7"] == "20"
