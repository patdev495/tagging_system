from datetime import datetime

from fastapi import HTTPException
from sqlalchemy import update
from sqlalchemy.orm import Session

from src.core import models
from src.features.carton.erro_04_sn_allocator import (
    Erro04CartonSNPlan,
    format_erro_04_sequence,
    parse_erro_04_sequence,
    pd027032_date_code,
)


def plan_erro_06_carton_sn(
    db: Session, product: models.Product, printed_at: datetime, *, sequence: int | None = None,
    lock: bool = False,
) -> Erro04CartonSNPlan:
    prefix = (product.carton_id_prefix or "").strip().upper()
    if prefix not in {"H", "K"}:
        raise HTTPException(status_code=400, detail="Erro 06 Product requires carton_id_prefix H or K.")

    ymd = pd027032_date_code(printed_at)
    if lock and db.get_bind().dialect.name == "sqlite":
        # SQLite ignores SELECT FOR UPDATE. Acquire its writer lock before reading issued IDs.
        db.execute(update(models.Product).where(models.Product.id == product.id).values(
            carton_id_prefix=models.Product.carton_id_prefix,
        ).execution_options(synchronize_session=False))
    rows = db.query(models.Carton.carton_sn).filter(
        models.Carton.product_id == product.id,
        models.Carton.is_reprint == 0,
        models.Carton.carton_sn.like(f"_{ymd[0]}______"),
    )
    used = {value for (sn,) in rows if (value := parse_erro_04_sequence(sn)) is not None}
    if sequence is None:
        sequence = max(used, default=0) + 1
    elif sequence in used:
        raise HTTPException(status_code=409, detail="Số thứ tự Erro 06 đã được cấp cho mã hàng trong năm này.")

    return Erro04CartonSNPlan(
        carton_sn=f"{prefix}{ymd}{format_erro_04_sequence(sequence)}",
        sequence=sequence,
        date_code=printed_at.strftime("%y%m%d"),
        carton_id_prefix=prefix,
    )
