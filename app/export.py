"""Экспорт без промежуточных файлов на диске."""

from io import BytesIO
from zipfile import ZIP_DEFLATED, ZipFile

from fastapi import APIRouter, Depends, Response

from .auth import admin
from .storage import database

router = APIRouter()


@router.get(
    "/api/export",
    tags=["Экспорт"],
    dependencies=[Depends(admin)],
    response_class=Response,
    responses={
        200: {
            "content": {
                "application/zip": {"schema": {"type": "string", "format": "binary"}}
            }
        }
    },
)
def export():
    """Скачать исходный Markdown всех страниц с сохранением каталогов. Только admin."""
    output = BytesIO()
    with database() as db, ZipFile(output, "w", compression=ZIP_DEFLATED) as archive:
        for path, body in db.execute("SELECT path,body FROM pages ORDER BY path"):
            archive.writestr(path.lstrip("/") + ".md", body.encode("utf-8"))
    return Response(
        content=output.getvalue(),
        media_type="application/zip",
        headers={"Content-Disposition": 'attachment; filename="miniwiki.zip"'},
    )
