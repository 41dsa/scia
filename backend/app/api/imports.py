from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.services.import_service import DATA_TYPES, import_records, read_upload

router = APIRouter(prefix="/api/imports", tags=["imports"])
MAX_FILE_BYTES = 20 * 1024 * 1024


class ImportBody(BaseModel):
    data_type: str
    records: list[dict] = Field(min_length=1)


def _run(db: Session, data_type: str, records: list[dict]) -> dict:
    try:
        result = import_records(db, data_type, records)
        if result["created"] == 0 and result["updated"] == 0 and result["unchanged"] == 0:
            db.rollback()
            detail = result["skipped"][0]["reason"] if result["skipped"] else "没有可更新的记录"
            raise HTTPException(status_code=400, detail=detail)
        db.commit()
    except HTTPException:
        raise
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"导入失败：{exc}") from exc
    return result


@router.get("/types")
def types():
    return {
        "types": [
            {"value": key, "label": label}
            for key, label in DATA_TYPES.items()
        ]
    }


@router.post("")
def import_json(body: ImportBody, db: Session = Depends(get_db)):
    return _run(db, body.data_type, body.records)


@router.post("/file")
async def import_file(
    data_type: str = Form(...),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    filename = file.filename or ""
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="文件是空的")
    if len(content) > MAX_FILE_BYTES:
        raise HTTPException(status_code=400, detail="文件不能超过 20MB")
    try:
        data_type, records = read_upload(filename, content, data_type)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return _run(db, data_type, records)
