import sys
import time
import uuid
from typing import Literal

from pydantic import (
    AnyHttpUrl,
    Field,
    NonNegativeFloat,
    PositiveFloat,
    PositiveInt,
    SecretStr,
    field_validator,
)
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import create_engine
from sqlalchemy.orm import Session


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", hide_input_in_errors=True)
    db_pool_size: int | None = Field(None, ge=0)
    database_url: str = Field(pattern=r"^(postgresql\+psycopg|sqlite)://")
    jwt_secret: str = Field(min_length=32)
    confirmation_encryption_key: SecretStr = SecretStr("")

    @field_validator("confirmation_encryption_key")
    @classmethod
    def strong_key(cls, v):
        if 0 < len(v.get_secret_value()) < 32:
            raise ValueError("Use at least 32 random characters")
        return v

    eval_mode: bool = False
    speed: PositiveFloat = 20
    confirmation_seconds: PositiveInt = 300
    token_seconds: PositiveInt = 3600
    simulator: bool = True
    step_seconds: PositiveFloat = 60
    cors_origins: list[str] = []
    rate: PositiveInt = 20
    llm_provider: Literal["aicredits", "openai-compatible", "openai_compatible"] = (
        "aicredits"
    )
    llm_base_url: AnyHttpUrl = "https://aicredits.in/v1"
    llm_api_key: SecretStr = SecretStr("")
    llm_model: str = Field("google/gemini-3-flash-preview", min_length=1)
    llm_mode: Literal["json", "schema", "tools", "auto"] = "auto"

    @field_validator("llm_mode")
    @classmethod
    def select_mode(cls, mode, info):
        if mode != "auto":
            return mode
        verified = (
            str(info.data.get("llm_base_url")) == "https://aicredits.in/v1"
            and info.data.get("llm_model") == "google/gemini-3-flash-preview"
        )
        return "tools" if verified else "json"

    llm_input_per_million: NonNegativeFloat | None = None
    llm_output_per_million: NonNegativeFloat | None = None
    weather_enabled: bool = False
    voice_enabled: bool = True
    sarvam_stt_model: str = "saaras:v4"
    sarvam_tts_model: str = "bulbul:v3"
    sarvam_speaker: str = "shubh"
    voice_timeout: float = Field(15, ge=1, le=60)
    voice_seconds: int = Field(25, ge=1, le=30)
    voice_bytes: int = Field(960044, ge=1000, le=960044)
    voice_per_minute: int = Field(24, ge=1, le=120)
    sarvam_enabled: bool = True
    sarvam_api_key: SecretStr = SecretStr("")
    sarvam_translation_model: str = "mayura:v1"
    sarvam_chat_model: str = "sarvam-105b"
    mcp_server_url: AnyHttpUrl = "http://127.0.0.1:8000/mcp"
    agent_max_tool_calls: PositiveInt = 12
    agent_max_iterations: PositiveInt = 8
    agent_timeout_seconds: PositiveInt = 60

    @field_validator("llm_base_url", "mcp_server_url")
    @classmethod
    def secure(cls, url):
        if (
            url.username
            or url.password
            or url.query
            or url.fragment
            or (
                url.scheme != "https"
                and url.host not in ("127.0.0.1", "localhost", "[::1]")
            )
        ):
            raise ValueError("Use HTTPS or loopback without embedded credentials")
        return url


cfg = Settings()


def pool_options(settings):
    from sqlalchemy.engine import make_url

    url = make_url(settings.database_url)
    if url.get_backend_name() != "postgresql":
        return {}
    size = settings.db_pool_size
    # The local Windows pgserver process can take seconds to spawn a backend.
    # Queue short transactions instead of spinning up a connection per waiter.
    if (
        size is None
        and sys.platform == "win32"
        and url.host in {"127.0.0.1", "localhost"}
        and url.port == 55439
    ):
        size = 1
    return dict(pool_size=size, max_overflow=0) if size else {}


engine = create_engine(
    cfg.database_url, hide_parameters=True, pool_pre_ping=True, **pool_options(cfg)
)


def db():
    with Session(engine) as s, s.begin():
        if engine.dialect.name == "sqlite":
            s.connection().exec_driver_sql("PRAGMA foreign_keys=ON")
            s.connection().exec_driver_sql("BEGIN IMMEDIATE")
        yield s


def uid():
    return uuid.uuid4().hex


def add(s, t, **values):
    row = {"id": uid(), "created": time.time(), **values}
    s.execute(t.insert(), row)
    return row


def rows(s, t, **where):
    return s.execute(t.select().filter_by(**where).order_by(t.c.id)).mappings().all()


def one(s, t, **where):
    return s.execute(t.select().filter_by(**where)).mappings().one_or_none()


def change(s, t, key, **values):
    s.execute(t.update().where(t.c.id == key).values(**values))


class Error(Exception):
    def __init__(self, code, status=409):
        self.code, self.status = code, status
