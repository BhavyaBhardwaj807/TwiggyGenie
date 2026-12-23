import asyncio
import json
import secrets

import httpx
import pytest
from pydantic import SecretStr

from app.agent import gateway
from app.core.runtime import Error, cfg


@pytest.mark.parametrize(
    "case", ["tools", "schema", "stream", "timeout", "bad", "limit", "down"]
)
def test_capability(monkeypatch, case):
    key = secrets.token_urlsafe(20)
    monkeypatch.setattr(cfg, "llm_api_key", SecretStr(key))
    monkeypatch.setattr(cfg, "llm_base_url", "https://example.invalid/compatible")

    def respond(req):
        assert str(req.url) == "https://example.invalid/compatible/chat/completions"
        assert req.headers["authorization"] == "Bearer " + key
        body = json.loads(req.content)
        if case == "timeout":
            raise httpx.ReadTimeout("timeout")
        if case == "limit":
            return httpx.Response(429)
        if case == "down":
            return httpx.Response(503)
        if case == "bad":
            return httpx.Response(200, json={"choices": []})
        if case == "stream":
            assert body["stream"]
            return httpx.Response(
                200,
                headers={"content-type": "text/event-stream"},
                text='data: {"choices":[{"delta":{"content":"OK"}}]}\n\ndata: [DONE]\n\n',
            )
        msg = {"content": '{"intent":"cart"}'}
        if case == "tools":
            assert body["tools"][0]["function"]["name"] == "Plan"
            msg = {
                "tool_calls": [
                    {"function": {"name": "Plan", "arguments": msg["content"]}}
                ]
            }
        else:
            assert body["response_format"]["type"] == "json_schema"
        return httpx.Response(200, json={"choices": [{"message": msg}]})

    monkeypatch.setattr(
        gateway,
        "requests_client",
        lambda: httpx.AsyncClient(transport=httpx.MockTransport(respond)),
    )
    task = gateway.complete([("human", "test")], case)
    codes = {
        "timeout": "LLM_TIMEOUT",
        "limit": "LLM_RATE_LIMIT",
        "down": "LLM_UNAVAILABLE",
        "bad": "LLM_INVALID_RESPONSE",
    }
    if case in codes:
        with pytest.raises(Error) as error:
            asyncio.run(task)
        assert error.value.code == codes[case]
    else:
        value, usage = asyncio.run(task)
        assert usage is None and value == (
            "OK" if case == "stream" else '{"intent":"cart"}'
        )


def test_native_mode_and_json_fallback():
    from app.agent import policy
    from app.agent.models import Plan
    from app.core.runtime import Settings

    pair = dict(
        llm_mode="auto",
        llm_model="google/gemini-3-flash-preview",
        llm_base_url="https://aicredits.in/v1",
    )
    assert Settings(**pair).llm_mode == "tools"
    assert Settings(**{**pair, "llm_model": "other"}).llm_mode == "json"
    assert Settings(**{**pair, "llm_mode": "json"}).llm_mode == "json"
    assert Plan.model_validate_json(
        gateway.unwrap('```json\n{"intent":"order","allergens":["moongphali"]}\n```')
    ).allergens == ["peanut"]
    assert policy.signals("I want dosa, moongphali should not be there.")[-1] == {
        "peanut"
    }
    with pytest.raises(ValueError):
        Plan(intent="order", allergens=["unknown"])


def test_encryption_scope(monkeypatch):
    from cryptography.fernet import InvalidToken

    from app.agent.api import cipher

    plaintext = secrets.token_bytes(32)
    encrypted = cipher("owner", "thread").encrypt(plaintext)
    monkeypatch.setattr(cfg, "jwt_secret", secrets.token_urlsafe(32))
    assert cipher("owner", "thread").decrypt(encrypted) == plaintext
    for user, key in [("other", "thread"), ("owner", "other")]:
        with pytest.raises(InvalidToken):
            cipher(user, key).decrypt(encrypted)
