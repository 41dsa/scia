from datetime import date, datetime


def fmt_dt(value: datetime | date | None) -> str | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%d %H:%M:%S")
    return value.isoformat()


def page_payload(items: list, total: int, page: int, page_size: int, summary: dict | None = None) -> dict:
    payload = {"items": items, "total": total, "page": page, "page_size": page_size}
    if summary is not None:
        payload["summary"] = summary
    return payload


def slice_query(query, page: int, page_size: int):
    total = query.order_by(None).count()
    rows = query.offset((page - 1) * page_size).limit(page_size).all()
    return total, rows


def apply_sort(query, model, sort_by: str | None, sort_order: str, allowed: set[str], default: str):
    column_name = sort_by if sort_by in allowed else default
    column = getattr(model, column_name)
    ordered = column.asc() if sort_order == "asc" else column.desc()
    return query.order_by(ordered, model.id.desc())
