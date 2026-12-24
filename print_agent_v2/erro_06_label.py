ERRO_06_SOURCES = (
    "UPC",
    "SKU",
    "CartonID",
    "SupplierPN",
    "PO",
    "Date",
    "QTY",
    "Rev",
    "SKUDescription",
)


def apply_erro_06_label_data(document, substrings: dict[str, str]) -> None:
    """Set the required Named Data Sources on the shared Erro 06 template."""
    values = {name: substrings.get(name, "") for name in ERRO_06_SOURCES}
    # Cartons printed before the Named Data Sources migration stored Qty in BTXML.
    if "QTY" not in substrings:
        values["QTY"] = substrings.get("Qty", "")

    missing = [name for name, value in values.items() if not value.strip()]
    if missing:
        raise ValueError(f"Erro 06 missing required fields: {', '.join(missing)}")

    for name, value in values.items():
        document.SetNamedSubStringValue(name, value)
