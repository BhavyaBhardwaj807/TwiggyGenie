import argparse
import os
import secrets
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, contextmanager

from reporting import report
from scenarios import ROOT, cases


def main():
    p = argparse.ArgumentParser()
    p.add_argument(
        "--mode", choices=["controlled", "live", "mcp"], default="controlled"
    )
    p.add_argument("--suite", default="original")
    p.add_argument("--ids", default="")
    p.add_argument("--limit", type=int, default=300)
    p.add_argument("--requests", type=int, default=12)
    p.add_argument("--workers", type=int, choices=range(1, 21), default=1)
    p.add_argument(
        "--tag", default="run", type=lambda s: "".join(c for c in s if c.isalnum())
    )
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--postgres", action="store_true")
    p.add_argument(
        "--strict",
        action="store_true",
        help="Exit nonzero after writing any failed cases",
    )
    p.add_argument(
        "--warm-pool",
        action="store_true",
        help="Open the persistent database pool before timing a local load test",
    )
    a = p.parse_args()
    if a.warm_pool and (not a.postgres or a.mode != "controlled" or a.suite != "load"):
        p.error("Pool warmup is only for controlled PostgreSQL load")
    live = a.mode == "live"
    names = a.suite.split(",")
    if a.mode == "mcp":
        names = ["mcp"]
    jobs = [
        x
        for x in cases()
        if (
            x["id"] in a.ids.split(",")
            if a.ids
            else x["suite"] in names
            or "all" in names
            and x["suite"] not in ["mcp", "heldout", "load"]
        )
    ]
    if "load" in names:
        jobs = [dict(jobs[0], id=f"L{i}", load=a.workers) for i in range(a.workers)]
    jobs = jobs[: max(a.limit, 0)]
    if not jobs or any((x["suite"] == "mcp") != (a.mode == "mcp") for x in jobs):
        p.error("Select matching scenarios and mode")
    if a.mode == "mcp" and a.workers != 1:
        p.error("Run mutable fixtures serially")
    if live and (
        a.workers != 1
        or any(x["suite"] in ["load", "reliability", "adversarial"] for x in jobs)
    ):
        p.error("live mode is serial and excludes stress and injection")
    if live and a.requests < 1:
        p.error("positive request cap required")
    if a.dry_run:
        print([x["id"] for x in jobs])
        return
    os.chdir(ROOT.parent / "backend")
    sys.path.insert(0, os.getcwd())
    from alembic import command
    from alembic.config import Config
    from dotenv import dotenv_values
    from sqlalchemy import create_engine
    from sqlalchemy.engine import make_url
    from sqlalchemy.orm import Session

    with tempfile.TemporaryDirectory() as tmp:
        db = "sqlite:///" + tmp + "/test.db"
        if a.postgres:
            url = make_url(
                os.getenv("TEST_DATABASE_URL") or dotenv_values(".env")["DATABASE_URL"]
            )
            admin = create_engine(url)
            schema = "eval_" + secrets.token_hex(12)
            with admin.begin() as con:
                con.exec_driver_sql("CREATE SCHEMA " + schema)
            db = url.update_query_dict(
                {"options": "-csearch_path=" + schema}
            ).render_as_string(hide_password=False)
        try:
            os.environ.update(
                DATABASE_URL=db,
                JWT_SECRET=secrets.token_hex(32),
                CONFIRMATION_ENCRYPTION_KEY=secrets.token_hex(32),
                EVAL_MODE="true",
                RATE="10000",
                STEP_SECONDS="60",
            )
            if not live:
                os.environ.update(LLM_API_KEY="", SARVAM_API_KEY="")
            if os.getenv("TWIGGY_PROFILE") == "before":
                os.environ["DB_POOL_SIZE"] = "0"
            import journey

            from app.core.runtime import cfg, engine
            from scripts.seed import seed
            from tests.test_mcp import url as serve

            command.upgrade(Config("alembic.ini"), "head")
            with Session(engine) as s, s.begin():
                seed(s)
            journey.install(live, a.requests)
            profile = os.getenv("TWIGGY_PROFILE")
            if profile:
                if (
                    profile not in ("before", "after")
                    or live
                    or not a.postgres
                    or a.suite != "load"
                ):
                    p.error("Profile only controlled PostgreSQL load")
                import pressure

                pressure.instrument()
            if a.warm_pool:
                with ExitStack() as opened:
                    for _ in range(engine.pool.size()):
                        opened.enter_context(engine.connect()).exec_driver_sql(
                            "SELECT 1"
                        )
            with contextmanager(serve.__wrapped__)() as endpoint:
                cfg.mcp_server_url = endpoint + "/mcp"

                def run(x):
                    return journey.execute(endpoint, x, a.mode)

                if profile:
                    pressure.run(endpoint, profile)
                    engine.dispose()
                    return
                if a.workers > 1:
                    with ThreadPoolExecutor(a.workers) as pool:
                        rows = list(pool.map(run, jobs))
                else:
                    rows = []
                    for x in jobs:
                        if live and journey.remaining <= 0:
                            break
                        rows.append(run(x))
            if rows:
                report(
                    rows,
                    a.mode,
                    a.tag,
                    (
                        "AI Credits"
                        if "aicredits.in" in str(cfg.llm_base_url)
                        else str(cfg.llm_provider)
                    )
                    if live
                    else a.mode,
                    cfg.llm_model if live else None,
                    vars(a),
                )
            engine.dispose()
            if a.strict and (
                len(rows) != len(jobs) or any(not row["passed"] for row in rows)
            ):
                raise SystemExit(1)
        finally:
            if a.postgres:
                with admin.begin() as con:
                    con.exec_driver_sql("DROP SCHEMA " + schema + " CASCADE")
                admin.dispose()


if __name__ == "__main__":
    main()
