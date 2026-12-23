import os
import secrets
import tempfile
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url

tmp = tempfile.TemporaryDirectory()
url = os.getenv("TEST_DATABASE_URL")
schema = "test_" + secrets.token_hex(8)
if url:
    admin = create_engine(url)
    with admin.begin() as con:
        con.exec_driver_sql("CREATE SCHEMA " + schema)
    url = (
        make_url(url)
        .update_query_dict({"options": "-csearch_path=" + schema})
        .render_as_string(hide_password=False)
    )
os.environ.update(
    DATABASE_URL=url or "sqlite:///" + str(Path(tmp.name) / "test.db"),
    LLM_API_KEY="",
    SARVAM_API_KEY="",
    CONFIRMATION_ENCRYPTION_KEY=secrets.token_urlsafe(48),
    JWT_SECRET=secrets.token_hex(32),
    EVAL_MODE="true",
    RATE="1000",
    STEP_SECONDS="60",
    SIMULATOR="true",
)


@pytest.fixture(scope="session", autouse=True)
def setup():
    from sqlalchemy.orm import Session

    from app.core.runtime import engine
    from scripts.seed import seed

    try:
        command.upgrade(Config("alembic.ini"), "head")
        with Session(engine) as s, s.begin():
            a = seed(s)
            assert [v["imported"] for v in a.values()] == [120, 3000]
            assert [v["skipped"] for v in seed(s).values()] == [120, 3000]
        yield
    finally:
        engine.dispose()
        if url:
            with admin.begin() as con:
                con.exec_driver_sql("DROP SCHEMA " + schema + " CASCADE")
            admin.dispose()
        tmp.cleanup()
