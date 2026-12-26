"""Контракт страниц, преобразование Markdown, запись и чтение."""

import json
import re
import sqlite3
import unicodedata

import bleach
import mistune
from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field, field_validator

from .auth import User, admin, mutation, writer
from .storage import database

router = APIRouter(prefix="/api", tags=["Страницы"])
ALLOWED = {
    "p",
    "strong",
    "em",
    "ol",
    "ul",
    "li",
    "pre",
    "code",
    "a",
    "br",
    "blockquote",
    "hr",
    "h1",
    "h2",
    "h3",
    "h4",
    "h5",
    "h6",
    "del",
    "table",
    "thead",
    "tbody",
    "tr",
    "th",
    "td",
}


def render(body):
    """Единственная точка преобразования пользовательского текста в HTML."""
    markdown = mistune.create_markdown(escape=True, plugins=["table", "strikethrough"])
    return bleach.clean(
        markdown(body),
        tags=ALLOWED,
        attributes={"a": ["href", "title"]},
        protocols={"https", "http", "mailto"},
        strip=True,
    )


class Draft(BaseModel):
    body: str = Field(max_length=100000)


class Page(Draft):
    path: str = Field(max_length=180)
    title: str = Field(max_length=140)
    tags: list[str] = Field(default_factory=list, max_length=12)

    @field_validator("path")
    @classmethod
    def clean_path(cls, value):
        value = unicodedata.normalize("NFC", value.strip()).lower()
        parts = value.removeprefix("/").split("/")
        if parts[0] in {"api", "static", "health", "openapi.json"} or len(parts) > 10:
            raise ValueError("Недопустимый раздел")
        for part in parts:
            if not re.fullmatch(r"[a-zа-яё0-9][a-zа-яё0-9_-]{0,59}", part):
                raise ValueError("В пути допустимы буквы, цифры, дефис и подчёркивание")
            if re.fullmatch(r"con|prn|aux|nul|com[1-9]|lpt[1-9]", part):
                raise ValueError("Зарезервированное имя файла")
        return "/" + "/".join(parts)

    @field_validator("title")
    @classmethod
    def clean_title(cls, value):
        if not value.strip():
            raise ValueError("Введите заголовок")
        return value.strip()

    @field_validator("tags")
    @classmethod
    def clean_tags(cls, values):
        tags = [s.strip().lower() for s in values if s.strip()]
        if any(not re.fullmatch(r"[\w-]{1,32}", t) for t in tags):
            raise ValueError("У тега не должно быть пробелов и спецсимволов")
        return list(dict.fromkeys(tags))


class Revision(Page):
    version: int = Field(ge=1)


class Article(Revision):
    id: int
    updated: str
    html: str


def article(row):
    return {**dict(row), "tags": json.loads(row["tags"]), "html": render(row["body"])}


def save(page, page_id=None):
    """Записать документ, исключив тихую перезапись чужих изменений."""
    fields = (
        page.path,
        page.title,
        page.body,
        json.dumps(page.tags, ensure_ascii=False),
    )
    with database() as db:
        try:
            if page_id is None:
                page_id = db.execute(
                    "INSERT INTO pages(path,title,body,tags) VALUES (?,?,?,?)", fields
                ).lastrowid
            else:
                changed = db.execute(
                    """
                    UPDATE pages SET path=?,title=?,body=?,tags=?,updated=CURRENT_TIMESTAMP,
                    version=version+1 WHERE id=? AND version=?""",
                    (*fields, page_id, page.version),
                )
                if not changed.rowcount:
                    if not db.execute(
                        "SELECT id FROM pages WHERE id=?", (page_id,)
                    ).fetchone():
                        raise HTTPException(404, "Страница удалена")
                    raise HTTPException(
                        409, "Страница уже изменена. Скопируйте текст и обновите её."
                    )
        except sqlite3.IntegrityError:
            raise HTTPException(409, "Этот путь уже занят") from None
        return article(
            db.execute("SELECT * FROM pages WHERE id=?", (page_id,)).fetchone()
        )


@router.post("/preview", dependencies=[Depends(mutation), Depends(writer)])
def preview(draft: Draft):
    """Показать очищенную разметку без записи в базу."""
    return {"html": render(draft.body)}


@router.post(
    "/pages",
    dependencies=[Depends(mutation), Depends(writer)],
    status_code=201,
    response_model=Article,
)
def create(page: Page):
    """Создать статью по уникальному пути."""
    return save(page)


@router.put(
    "/pages/{page_id}",
    dependencies=[Depends(mutation), Depends(writer)],
    response_model=Article,
)
def update(page_id: int, page: Revision):
    """Сохранить версию или вернуть 409 при конфликте."""
    return save(page, page_id)


@router.delete(
    "/pages/{page_id}",
    dependencies=[Depends(mutation), Depends(admin)],
    status_code=204,
)
def delete(page_id: int):
    """Удалить только выбранную запись, сохраняя вложенные пути."""
    with database() as db:
        if not db.execute("DELETE FROM pages WHERE id=?", (page_id,)).rowcount:
            raise HTTPException(404, "Страница не найдена")
    return Response(status_code=204)


@router.get("/pages/{path:path}", response_model=Article)
def read(path: str, user: User):
    """Прочитать статью по полному пути, например /api/pages/docs/nlp."""
    with database() as db:
        row = db.execute(
            "SELECT * FROM pages WHERE path=?", ("/" + path.lower(),)
        ).fetchone()
        if row is None or (
            user["role"] == "reader" and "public" not in json.loads(row["tags"])
        ):
            raise HTTPException(404, "Страница не найдена")
        return article(row)


def catalogue(public_only=False, q="", tag=""):
    """Сначала ограничить доступ, затем применить фильтры с учётом кириллицы."""
    with database() as db:
        db.create_function("fold", 1, str.casefold)
        rows = db.execute(
            """
            SELECT id,path,title,tags,updated,version,substr(body,1,145) AS excerpt
            FROM pages
            WHERE (?=0 OR EXISTS (SELECT 1 FROM json_each(tags) WHERE value='public'))
            AND (?='' OR EXISTS (SELECT 1 FROM json_each(tags) WHERE value=?))
            AND (instr(fold(title), ?) OR instr(fold(body), ?) OR instr(path, ?))
            ORDER BY updated DESC,id DESC
        """,
            (public_only, tag, tag, q, q, q),
        )
        return [{**dict(row), "tags": json.loads(row["tags"])} for row in rows]


@router.get("/pages")
def listing(user: User, q: str = "", tag: str = ""):
    """Найти по заголовку, тексту или пути, дополнительно отфильтровать по тегу."""
    return catalogue(
        user["role"] == "reader", q.strip().casefold(), tag.strip().lower()
    )


@router.get("/tags")
def tags(user: User):
    """Вернуть уникальные теги видимых страниц."""
    return sorted(
        {tag for item in catalogue(user["role"] == "reader") for tag in item["tags"]}
    )


@router.get("/tree")
def tree(user: User):
    """Построить иерархию видимых страниц, сохраняя промежуточные каталоги."""
    root = {}
    for item in sorted(catalogue(user["role"] == "reader"), key=lambda x: x["path"]):
        branch = root
        for segment in item["path"][1:].split("/"):
            node = branch.setdefault(
                segment, {"title": segment, "path": None, "children": {}}
            )
            branch = node["children"]
        node.update(title=item["title"], path=item["path"])
    return root
