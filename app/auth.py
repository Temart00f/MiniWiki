"""Серверные сессии, выдача ролей и проверка прав."""

import hashlib
import os
import secrets
import sqlite3
import time
from pathlib import Path
from typing import Annotated, Literal

from cryptography.exceptions import InvalidKey
from cryptography.hazmat.primitives.kdf.argon2 import Argon2id
from fastapi import APIRouter, Cookie, Depends, Header, HTTPException, Response
from pydantic import BaseModel, Field, SecretStr

from .storage import database

SESSION_TTL = 12 * 3600
router = APIRouter(prefix="/api", tags=["Пользователи"])


class Login(BaseModel):
    username: str = Field(pattern=r"^[a-zA-Z0-9._-]{1,48}$")
    password: SecretStr = Field(min_length=1, max_length=256)


class NewUser(Login):
    role: Literal["admin", "editor", "reader"]
    password: SecretStr = Field(min_length=10, max_length=256)


class Profile(BaseModel):
    username: str
    role: str


def hash_password(password):
    """Сохранить параметры Argon2id, соль и результат в формате PHC."""
    kdf = Argon2id(
        salt=secrets.token_bytes(16),
        length=32,
        iterations=2,
        lanes=1,
        memory_cost=19456,
    )
    return kdf.derive_phc_encoded(password.encode())


def add_user(db, user):
    try:
        db.execute(
            "INSERT INTO users(username,hash,role) VALUES (?,?,?)",
            (
                user.username.lower(),
                hash_password(user.password.get_secret_value()),
                user.role,
            ),
        )
    except sqlite3.IntegrityError:
        raise HTTPException(409, "Логин занят") from None


def bootstrap():
    with database() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS users(
            username TEXT PRIMARY KEY, hash TEXT NOT NULL, role TEXT NOT NULL
            CHECK(role IN ('admin','editor','reader')));
        CREATE TABLE IF NOT EXISTS sessions(
            digest TEXT PRIMARY KEY, username TEXT NOT NULL REFERENCES users(username),
            expires INTEGER NOT NULL);
        """)
        if not db.execute("SELECT 1 FROM users WHERE role='admin'").fetchone():
            name = os.getenv("ADMIN_USERNAME", "admin")
            password = os.getenv("ADMIN_PASSWORD", "")
            if not 10 <= len(password) <= 256:
                raise RuntimeError(
                    "Укажите ADMIN_PASSWORD длиной от 10 до 256 символов"
                )
            add_user(db, NewUser(username=name, password=password, role="admin"))


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def current(wiki_session: str = Cookie(default="")):
    with database() as db:
        row = db.execute(
            """SELECT username,role FROM sessions JOIN users USING(username)
                           WHERE digest=? AND expires>?""",
            (digest(wiki_session), int(time.time())),
        ).fetchone()
        if not row:
            raise HTTPException(401, "Войдите в систему")
        return dict(row)


User = Annotated[dict, Depends(current)]


def writer(user: User):
    if user["role"] not in ("admin", "editor"):
        raise HTTPException(403, "Нужны права редактора")


def admin(user: User):
    if user["role"] != "admin":
        raise HTTPException(403, "Нужны права администратора")


def mutation(
    x_wiki: str = Header(default="", description="Для изменения данных передайте 1"),
):
    if x_wiki != "1":
        raise HTTPException(403, "Нужен заголовок X-Wiki: 1")


@router.post("/login", dependencies=[Depends(mutation)], response_model=Profile)
def login(data: Login, response: Response):
    """Начать сессию на 12 часов. Браузер сохранит HttpOnly cookie."""
    with database() as db:
        row = db.execute(
            "SELECT * FROM users WHERE username=?", (data.username.lower(),)
        ).fetchone()
        try:
            if not row:
                raise InvalidKey
            Argon2id.verify_phc_encoded(
                data.password.get_secret_value().encode(), row["hash"]
            )
        except InvalidKey:
            raise HTTPException(401, "Неверный логин или пароль") from None
        if row["role"] == "admin" and os.getenv("WIKI_INITIAL") == "1":
            initial = Path(os.environ["WIKI_DB"]).parent / "initial-password"
            initial.unlink(missing_ok=True)
        token = secrets.token_urlsafe(32)
        now = int(time.time())
        db.execute("DELETE FROM sessions WHERE expires<=?", (now,))
        db.execute(
            "INSERT INTO sessions VALUES (?,?,?)",
            (digest(token), row["username"], now + SESSION_TTL),
        )
        response.set_cookie(
            "wiki_session",
            token,
            httponly=True,
            samesite="strict",
            secure=os.getenv("COOKIE_SECURE") == "1",
            max_age=SESSION_TTL,
        )
        return Profile(username=row["username"], role=row["role"])


@router.post("/logout", dependencies=[Depends(mutation)], status_code=204)
def logout(wiki_session: str = Cookie(default="")):
    """Отозвать сессию в БД и удалить cookie."""
    with database() as db:
        db.execute("DELETE FROM sessions WHERE digest=?", (digest(wiki_session),))
    response = Response(status_code=204)
    response.delete_cookie("wiki_session")
    return response


@router.get("/me", response_model=Profile)
def profile(user: User):
    """Показать текущий логин и роль."""
    return user


@router.get("/users", dependencies=[Depends(admin)], response_model=list[Profile])
def users():
    """Список пользователей для администратора."""
    with database() as db:
        return [
            dict(row)
            for row in db.execute("SELECT username,role FROM users ORDER BY username")
        ]


@router.post(
    "/users",
    dependencies=[Depends(mutation), Depends(admin)],
    status_code=201,
    response_model=Profile,
)
def register(user: NewUser):
    """Создать пользователя. Пароль от 10 символов."""
    with database() as db:
        add_user(db, user)
    return Profile(username=user.username.lower(), role=user.role)
