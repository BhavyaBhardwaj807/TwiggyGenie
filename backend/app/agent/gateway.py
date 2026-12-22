"""OpenAI-compatible Chat Completions. No implicit retries or redirects."""

import json
import re

import httpx

from app.agent.models import Plan
from app.core.runtime import Error, cfg


def unwrap(value):
    # Accept a single JSON fence, never extract embedded fragments from prose.
    match = re.fullmatch(r"\s*```(?:json)?\s*(\{.*\})\s*```\s*", value, re.I | re.S)
    return match[1] if match else value


def requests_client():
    return httpx.AsyncClient(timeout=20, trust_env=False, follow_redirects=False)


def headers():
    key = cfg.llm_api_key.get_secret_value()
    if not key:
        raise Error("LLM_NOT_CONFIGURED")
    return {"Authorization": "Bearer " + key}


async def complete(messages, mode="json", schema=Plan):
    body = dict(
        model=cfg.llm_model,
        messages=[
            dict(role="user" if role == "human" else role, content=text)
            for role, text in messages
        ],
    )
    if mode == "schema":
        body["response_format"] = {
            "type": "json_schema",
            "json_schema": {
                "name": schema.__name__,
                "schema": schema.model_json_schema(),
            },
        }
    if mode == "tools":
        body["tools"] = [
            dict(
                type="function",
                function=dict(
                    name=schema.__name__, parameters=schema.model_json_schema()
                ),
            )
        ]
        body["tool_choice"] = dict(type="function", function=dict(name=schema.__name__))
    url = str(cfg.llm_base_url).rstrip("/") + "/chat/completions"
    try:
        async with requests_client() as h:
            if mode == "stream":
                parts = []
                usage = None
                async with h.stream(
                    "POST", url, headers=headers(), json={**body, "stream": True}
                ) as r:
                    r.raise_for_status()
                    if "text/event-stream" not in r.headers.get("content-type", ""):
                        raise ValueError
                    async for line in r.aiter_lines():
                        if not line.startswith("data:"):
                            continue
                        chunk = line[5:].strip()
                        if chunk == "[DONE]":
                            break
                        data = json.loads(chunk)
                        if data.get("usage"):
                            usage = data["usage"]
                        if data.get("choices"):
                            parts.append(
                                data["choices"][0]["delta"].get("content") or ""
                            )
                return "".join(parts), usage
            r = await h.post(url, headers=headers(), json=body)
            data = r.raise_for_status().json()
            message = data["choices"][0]["message"]
            if mode == "tools":
                calls = message["tool_calls"]
                if len(calls) != 1 or calls[0]["function"]["name"] != schema.__name__:
                    raise ValueError
                content = calls[0]["function"]["arguments"]
            else:
                content = message["content"]
            if not isinstance(content, str):
                raise ValueError
            return unwrap(content) if mode == "json" else content, data.get("usage")
    except httpx.HTTPStatusError as exc:
        raise Error(
            "LLM_RATE_LIMIT" if exc.response.status_code == 429 else "LLM_UNAVAILABLE"
        )
    except httpx.TimeoutException:
        raise Error("LLM_TIMEOUT")
    except httpx.HTTPError:
        raise Error("LLM_UNAVAILABLE")
    except (IndexError, KeyError, ValueError, TypeError, AttributeError):
        raise Error("LLM_INVALID_RESPONSE")
