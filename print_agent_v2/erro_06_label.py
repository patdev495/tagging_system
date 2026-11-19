from base64 import b64encode
from xml.etree import ElementTree as ET


_ERRO_06_LABEL_OBJECTS = (
    ("UPC", 1, "条形码 1", ""), ("UPC", 2, "文本 15", "UPC:"),
    ("SKU", 1, "条形码 2", ""), ("SKU", 2, "文本 16", "SKU:"),
    ("CartonID", 1, "条形码 5", ""), ("CartonID", 2, "文本 8", ""),
    ("SupplierPN", 1, "条形码 3", ""), ("SupplierPN", 2, "文本 17", "Supplier PN:"),
    ("PO", 1, "条形码 4", ""), ("PO", 2, "文本 20", "PO#:"),
    ("Date", 1, "条形码 6", ""), ("Date", 2, "文本 21", "Date:"),
    ("Qty", 1, "条形码 7", ""), ("Qty", 2, "文本 22", "Q'ty: "),
    ("Rev", 2, "文本 23", "Rev:"),
    ("SKUDescription", 2, "文本 19", ""),
)


def apply_erro_06_label_data(document, substrings):
    """Load the embedded data of the shared BarTender layout, then verify its rendered values."""
    missing = sorted({key for key, *_ in _ERRO_06_LABEL_OBJECTS if not substrings.get(key, "").strip()})
    if missing:
        raise ValueError(f"Erro 06 missing required fields: {', '.join(missing)}")

    command = ET.Element("Command")
    merge = ET.SubElement(command, "DataMerge")
    expected = {}
    for key, object_type, name, prefix in _ERRO_06_LABEL_OBJECTS:
        value = prefix + substrings[key]
        obj = ET.SubElement(merge, "Object", Name=name, Type=str(object_type))
        source = ET.SubElement(obj, "SubString", Position="0")
        ET.SubElement(source, "Value", Encoding="base64").text = b64encode(value.encode("utf-16le")).decode("ascii")
        # The vertical display retains only the human-readable label as a template transform.
        expected[name] = "Carton ID:" + value if name == "文本 8" else value

    objects = document.Objects
    if not objects.ImportDataSourceValuesFromXML(ET.tostring(command, encoding="unicode", xml_declaration=True)):
        raise RuntimeError("BarTender rejected Erro 06 template data.")
    for name, value in expected.items():
        if objects.Find(name).Value != value:
            raise RuntimeError(f"Erro 06 template did not apply data to {name}.")
