"""Explicitly approved, read-only live discovery verification.

Run from backend with python -m scripts.live_semantic_verification.
Use --approve-paid --targeted for four category probes, or --approve-paid
for the full benchmark. Never retries provider inference.
"""

import argparse
import contextvars
import json
import os
import secrets
import socket
import subprocess
import tempfile
import threading
import time
import urllib.request
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--approve-paid", action="store_true")
    mode.add_argument("--replay", action="store_true")
    parser.add_argument(
        "--targeted", action="store_true", help="Run only the four category probes"
    )
    options = parser.parse_args()
    if not (options.approve_paid or options.replay):
        parser.error("Explicit approval is required for paid inference")
    if options.targeted and options.replay:
        parser.error("Targeted category probes require a live run")
    model_limit = 4 if options.targeted else 11
    mcp_limit = 48 if options.targeted else 132

    root = Path(__file__).resolve().parents[2]
    with tempfile.TemporaryDirectory() as tmp, socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        os.environ.update(
            DATABASE_URL="sqlite:///" + str(Path(tmp) / "verification.db"),
            JWT_SECRET=secrets.token_urlsafe(48),
            CONFIRMATION_ENCRYPTION_KEY=secrets.token_urlsafe(48),
            MCP_SERVER_URL=f"http://127.0.0.1:{port}/mcp",
            SIMULATOR="false",
            WEATHER_ENABLED="false",
            RATE="500",
            EVAL_MODE="false",
            AGENT_MAX_TOOL_CALLS="12",
        )
        import uvicorn
        from alembic import command
        from alembic.config import Config
        from sqlalchemy.orm import Session

        from app.agent import api, client, providers
        from app.agent.workflow import Workflow
        from app.core.runtime import Error, cfg, engine
        from app.main import app
        from scripts.seed import seed

        if not options.replay and (
            cfg.llm_base_url.host != "aicredits.in"
            or not cfg.llm_api_key.get_secret_value()
        ):
            raise SystemExit("Configured AI Credits credentials are required")

        current = contextvars.ContextVar("verification_turn", default=None)
        records = []
        counts = dict(model=0, translation=0, mcp=0)
        reason, translate, call = (
            providers.reason,
            providers.translate,
            client.Client.call,
        )
        run_turn = api.run_turn
        connect = client.connect

        async def traced_reason(turn, *args):
            if options.replay:
                raise Error("LIVE_DISABLED")
            if counts["model"] >= model_limit:
                raise Error("LIVE_LIMIT")
            counts["model"] += 1
            result = await reason(turn, *args)
            if row := current.get():
                row["model_plan"] = result.model_dump()
            return result

        async def traced_translate(text):
            if options.replay:
                raise Error("LIVE_DISABLED")
            if counts["translation"] >= model_limit:
                raise Error("LIVE_LIMIT")
            counts["translation"] += 1
            return await translate(text)

        from contextlib import asynccontextmanager

        @asynccontextmanager
        async def traced_connect(token):
            async with connect(token) as session:
                yield session

        async def traced_call(self, name, **args):
            if name not in {"view_cart", "search_restaurants", "get_menu"}:
                raise Error("LIVE_READ_ONLY")
            if counts["mcp"] >= mcp_limit:
                raise Error("LIVE_LIMIT")
            counts["mcp"] += 1
            entry = dict(tool=name, arguments=args)
            if row := current.get():
                row["tools"].append(entry)
            result = await call(self, name, **args)
            if name == "search_restaurants":
                matches = result["restaurants"]
                entry["result_count"] = len(matches)
                entry["matches"] = [
                    dict(restaurant=r["id"], dish=r["matching_dish"])
                    for r in matches[:5]
                ]
            elif name == "get_menu":
                entry["result_count"] = len(result["dishes"])
                entry["matches"] = result["dishes"][:5]
            return result

        async def traced_turn(state, secret, user, token, message, mid, emit):
            row = dict(input=message.text, tools=[])
            records.append(row)
            marker = current.set(row)
            started = time.monotonic()
            try:
                return await run_turn(state, secret, user, token, message, mid, emit)
            finally:
                row["elapsed_ms"] = round((time.monotonic() - started) * 1000)
                row["grounded_plan"] = state.active.model_dump()
                if state.messages and state.messages[-1].id == mid:
                    turn = state.messages[-1]
                    row.update(
                        normalized=turn.normalized,
                        reply=turn.reply,
                        error=turn.error,
                        metrics=turn.metrics.model_dump(),
                        recommendations=[r.model_dump() for r in turn.recommendations],
                    )
                current.reset(marker)

        async def deny_write(*args, **kwargs):
            raise Error("LIVE_READ_ONLY")

        providers.reason, providers.translate = traced_reason, traced_translate
        client.Client.call, client.connect = traced_call, traced_connect
        api.run_turn = traced_turn
        Workflow.edit = Workflow.preview = Workflow.checkout = deny_write
        command.upgrade(Config("alembic.ini"), "head")
        with Session(engine) as s, s.begin():
            seed(s)
        server = uvicorn.Server(
            uvicorn.Config(app, log_level="critical", access_log=False, ws="none")
        )
        thread = threading.Thread(
            target=server.run, kwargs={"sockets": [sock]}, daemon=True
        )
        thread.start()
        process = None
        browser_results = []
        try:
            for _ in range(300):
                if server.started:
                    break
                time.sleep(0.1)
            if not server.started:
                raise RuntimeError("Backend did not start")
            with socket.socket() as web_sock:
                web_sock.bind(("127.0.0.1", 0))
                web_port = web_sock.getsockname()[1]
            web_url = f"http://127.0.0.1:{web_port}"
            env = dict(
                os.environ,
                TWIGGY_API_URL=f"http://127.0.0.1:{port}",
                APP_ORIGIN=web_url,
                LIVE_WEB_URL=web_url,
            )
            if options.replay:
                env["LIVE_REPLAY_FILE"] = str(
                    root / "specs/semantic-food-discovery/LIVE_VERIFICATION.json"
                )
            else:
                env.pop("LIVE_REPLAY_FILE", None)
            if options.targeted:
                env["LIVE_CATEGORY_TARGETED"] = "1"
            else:
                env.pop("LIVE_CATEGORY_TARGETED", None)
            frontend = root / "frontend"
            process = subprocess.Popen(
                [
                    "node",
                    str(frontend / "node_modules/next/dist/bin/next"),
                    "start",
                    "-H",
                    "127.0.0.1",
                    "-p",
                    str(web_port),
                ],
                cwd=frontend,
                env=env,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            for _ in range(300):
                try:
                    with urllib.request.urlopen(web_url, timeout=1):
                        break
                except OSError:
                    if process.poll() is not None:
                        raise RuntimeError("Frontend did not start")
                    time.sleep(0.2)
            else:
                raise RuntimeError("Frontend startup timed out")
            result = subprocess.run(
                ["node", str(frontend / "scripts/semantic-live-browser.mjs")],
                cwd=frontend,
                env=env,
                capture_output=True,
                text=True,
                encoding="utf8",
                timeout=900,
                check=False,
            )
            if result.returncode == 0:
                browser_results = json.loads(result.stdout)
        finally:
            report = dict(
                model=cfg.llm_model,
                limits=dict(model=model_limit, translation=model_limit, mcp=mcp_limit),
                counts=counts,
                turns=records,
                browser=browser_results,
            )
            out = (
                root
                / "specs/semantic-food-discovery"
                / (
                    "CATEGORY_LIVE_VERIFICATION.json"
                    if options.targeted
                    else "BROWSER_REPLAY.json"
                    if options.replay
                    else "LIVE_VERIFICATION.json"
                )
            )
            out.write_text(
                json.dumps(report, ensure_ascii=True, indent=2), encoding="utf8"
            )
            if process and process.poll() is None:
                process.terminate()
                process.wait(timeout=15)
            server.should_exit = True
            thread.join(timeout=20)
            engine.dispose()
        print(
            f"Recorded {len(records)} turns, {len(browser_results)} browser results; {counts}"
        )


if __name__ == "__main__":
    main()
