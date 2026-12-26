"""Run the real HTTP stack on a disposable database for browser journeys."""

import asyncio
import os
import secrets
import sys
import tempfile
from pathlib import Path


def main():
    import uvicorn
    from alembic import command
    from alembic.config import Config
    from sqlalchemy.orm import Session

    live = "--live" in sys.argv
    port = 8125 if live else 8126
    with tempfile.TemporaryDirectory() as folder:
        os.environ.update(
            DATABASE_URL="sqlite:///" + str(Path(folder) / "web.db"),
            JWT_SECRET=secrets.token_urlsafe(32),
            CONFIRMATION_ENCRYPTION_KEY=secrets.token_urlsafe(48),
            MCP_SERVER_URL=f"http://127.0.0.1:{port}/mcp",
            RATE="500",
            EVAL_MODE="false",
            SIMULATOR="true",
            CONFIRMATION_SECONDS="300" if live else "40",
        )
        if not live:
            os.environ.update(
                LLM_API_KEY="",
                SARVAM_API_KEY=secrets.token_urlsafe(20),
                SARVAM_ENABLED="true",
            )
        from app.agent import providers
        from app.agent.models import Plan
        from app.main import app, engine
        from scripts.seed import seed

        command.upgrade(Config("alembic.ini"), "head")
        with Session(engine) as s, s.begin():
            seed(s)

        async def fake(turn, context, schemas):
            text = turn.original.lower()
            if "second" in text:
                return Plan(intent="order")
            if "quantity" in text:
                return Plan(intent="quantity", quantity=2)
            if "six" in text:
                return Plan(intent="order", dish="Mysore Masala Dosa", quantity=6)
            if "nice" in text:
                return Plan(intent="clarify")
            return Plan(intent="discover", dish="Dosa" if "dosa" in text else None)

        async def translate(text):
            return text

        if not live:
            providers.reason = fake
            providers.translate = translate
        try:
            if "--managed" in sys.argv:
                server = uvicorn.Server(
                    uvicorn.Config(
                        app,
                        host="127.0.0.1",
                        port=port,
                        access_log=False,
                        log_level="warning",
                        ws="none",
                    )
                )

                @app.post("/__twiggy_test_shutdown", include_in_schema=False)
                async def shutdown():
                    asyncio.get_running_loop().call_later(
                        0.1, setattr, server, "should_exit", True
                    )
                    return {"stopping": True}

                server.run()
            else:
                uvicorn.run(
                    app,
                    host="127.0.0.1",
                    port=port,
                    access_log=False,
                    log_level="warning",
                    ws="none",
                )
        finally:
            engine.dispose()


if __name__ == "__main__":
    main()
