from fastapi import HTTPException, Query
from sqlalchemy.orm import Session


def paging(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    keyword: str = Query(""),
    sort_by: str | None = Query(None),
    sort_order: str = Query("desc"),
) -> dict:
    return {
        "page": page,
        "page_size": page_size,
        "keyword": keyword.strip(),
        "sort_by": sort_by,
        "sort_order": "asc" if sort_order == "asc" else "desc",
    }


def one_or_404(db: Session, model, key: str, code_field: str = "code"):
    text = str(key)
    if text.isdigit():
        found = db.get(model, int(text))
        if found is not None:
            return found
    found = db.query(model).filter(getattr(model, code_field) == text).one_or_none()
    if found is None:
        raise HTTPException(status_code=404, detail="记录不存在")
    return found
