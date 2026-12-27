import time

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from sqlalchemy.exc import IntegrityError

from app.core.runtime import Error, cfg, one
from app.database.schema import users
from app.users.service import create

hasher = PasswordHasher()
dummy = hasher.hash("unusable")


def token(u):
    return {
        "token": jwt.encode(
            {"sub": u["id"], "exp": int(time.time()) + cfg.token_seconds},
            cfg.jwt_secret,
            algorithm="HS256",
        )
    }


def mcp_token(u):
    expires = int(time.time()) + 900
    return {
        "token": jwt.encode(
            {"sub": u["id"], "exp": expires, "aud": "twiggy-mcp"},
            cfg.jwt_secret,
            algorithm="HS256",
        ),
        "expires_at": expires,
    }


def authenticate(s, value, *, mcp=False):
    try:
        claims = jwt.decode(
            value,
            cfg.jwt_secret,
            algorithms=["HS256"],
            audience="twiggy-mcp" if mcp else None,
            options={"require": ["exp", "sub"]},
        )
        key = claims["sub"]
    except jwt.InvalidTokenError:
        raise Error("INVALID_TOKEN", 401)
    u = s.execute(users.select().filter_by(id=key).with_for_update()).mappings().first()
    if not u:
        raise Error("INVALID_TOKEN", 401)
    return u


def register(s, p):
    try:
        return token(create(s, p, p.email.lower(), hasher.hash(p.password)))
    except IntegrityError:
        raise Error("EMAIL_CONFLICT")


def login(s, p):
    u = one(s, users, email=p.email.lower())
    try:
        hasher.verify(u["password"] if u else dummy, p.password)
    except VerifyMismatchError:
        raise Error("INVALID_CREDENTIALS", 401)
    if not u:
        raise Error("INVALID_CREDENTIALS", 401)
    return token(u)
