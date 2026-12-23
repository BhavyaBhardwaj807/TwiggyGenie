"""Opt-in probes using synthetic data only. Never print headers or raw error bodies."""

import asyncio

import httpx
from pydantic import BaseModel

from app.agent.gateway import complete, headers, requests_client
from app.agent.models import Plan
from app.agent.policy import signals
from app.agent.providers import translate
from app.core.runtime import Error, cfg


class Echo(BaseModel):
    number: int


def usage(raw):
    return {
        k: v
        for k, v in (raw or {}).items()
        if k in ("prompt_tokens", "completion_tokens", "total_tokens")
        and type(v) is int
    }


async def multiple():
    body = dict(
        model=cfg.llm_model,
        messages=[
            dict(
                role="user",
                content="Call Echo twice in the same response, once with number 7 and once with number 13. Do not return text.",
            )
        ],
        tools=[
            dict(
                type="function",
                function=dict(name="Echo", parameters=Echo.model_json_schema()),
            )
        ],
        tool_choice="required",
        parallel_tool_calls=True,
    )
    async with requests_client() as h:
        result = (
            (
                await h.post(
                    str(cfg.llm_base_url).rstrip("/") + "/chat/completions",
                    headers=headers(),
                    json=body,
                )
            )
            .raise_for_status()
            .json()
        )
        calls = result["choices"][0]["message"]["tool_calls"]
        return len(calls) == 2 and len({c["id"] for c in calls}) == 2 and sorted(
            Echo.model_validate_json(c["function"]["arguments"]).number
            for c in calls
            if c["function"]["name"] == "Echo"
        ) == [7, 13], result.get("usage")


async def probe():
    if cfg.llm_api_key.get_secret_value():
        try:
            async with requests_client() as h:
                data = (
                    (
                        await h.get(
                            str(cfg.llm_base_url).rstrip("/") + "/models",
                            headers=headers(),
                        )
                    )
                    .raise_for_status()
                    .json()["data"]
                )
                print(
                    "models",
                    len(data),
                    "listed",
                    any(r["id"] == cfg.llm_model for r in data),
                )
        except Exception as exc:
            print("discovery", type(exc).__name__)
        for mode, value in [
            ("tools", 7),
            ("tools", 13),
            ("plan", 2),
            ("multiple", 0),
            ("schema", 11),
            ("stream", 7),
            ("json", 7),
        ]:
            try:
                if mode == "multiple":
                    ok, raw = await multiple()
                elif mode == "plan":
                    text, raw = await complete(
                        [
                            (
                                "human",
                                "Use Plan for this instruction: Order two vegetarian dosas under 500 rupees, no peanuts. Use intent order, diet veg, allergens [peanut], quantity 2 and budget 500.",
                            )
                        ],
                        "tools",
                        Plan,
                    )
                    p = Plan.model_validate_json(text)
                    ok = (p.intent, p.diet, p.quantity, p.budget, p.allergens) == (
                        "order",
                        "veg",
                        2,
                        500,
                        ["peanut"],
                    )
                else:
                    query = (
                        "Reply only with the digit 7"
                        if mode == "stream"
                        else f"Return a JSON object with number {value} using Echo if available."
                    )
                    content, raw = await complete([("human", query)], mode, Echo)
                    ok = (
                        content.strip() == "7"
                        if mode == "stream"
                        else Echo.model_validate_json(content) == Echo(number=value)
                    )
                print(mode, value, ok, usage(raw), flush=True)
            except Exception as exc:
                print(
                    mode,
                    "failed",
                    exc.code if isinstance(exc, Error) else type(exc).__name__,
                    exc.response.status_code
                    if isinstance(exc, httpx.HTTPStatusError)
                    else "",
                    flush=True,
                )
    else:
        print("No LLM key")
    if cfg.sarvam_enabled and cfg.sarvam_api_key.get_secret_value():
        try:
            result = await translate(
                "Mujhe dosa chahiye, moongfali bilkul nahi honi chahiye."
            )
            print(
                "Sarvam",
                "dosa" in result.lower(),
                "peanut exclusion preserved",
                "peanut" in signals(result)[-1],
            )
        except Exception as exc:
            print(
                "Sarvam failed",
                type(exc).__name__,
                exc.response.status_code
                if isinstance(exc, httpx.HTTPStatusError)
                else "",
            )


if __name__ == "__main__":
    asyncio.run(probe())
