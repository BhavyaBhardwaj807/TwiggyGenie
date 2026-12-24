import base64
import io
import wave

import httpx
import pytest
from pydantic import SecretStr

from app import voice
from app.agent.models import Plan, Turn
from app.agent.policy import reconcile
from app.core.runtime import Error, cfg
from tests.test_agent import chat as chat
from tests.test_mcp import headers, token
from tests.test_mcp import url as url


def audio(seconds=1):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as out:
        out.setparams((1, 2, 16000, 0, "NONE", "NONE"))
        out.writeframes(b"\x80\x00" * 16000 * seconds)
    return buf.getvalue()


@pytest.fixture
def api(url, monkeypatch):
    monkeypatch.setattr(cfg, "sarvam_api_key", SecretStr("fixture"))
    monkeypatch.setattr(cfg, "voice_enabled", True)
    with httpx.Client(base_url=url, headers=headers(token(url)), trust_env=False) as h:
        yield h


path = "/api/voice/transcribe"
speech = "/api/voice/synthesize"


def upload(h, b):
    return h.post(path, files={"file": ("fake.webm", b, "audio/webm")})


def test_bad_inputs(api, monkeypatch):
    for b in (b"", b"bad", audio()[:-2], audio()[:44] + bytes(32000)):
        assert upload(api, b).status_code == 422
    assert upload(api, audio(31)).status_code == 413
    monkeypatch.setattr(cfg, "voice_seconds", 1)
    assert upload(api, audio(2)).status_code == 413
    assert api.post(path, headers={"Authorization": ""}).status_code == 401
    assert api.post(speech, json={"text": "speak it"}).status_code == 422
    monkeypatch.setattr(cfg, "voice_per_minute", 1)
    assert upload(api, audio()).status_code == 429
    monkeypatch.setattr(cfg, "voice_enabled", False)
    assert upload(api, audio()).status_code == 503
    assert api.get("/api/cart").status_code == 200


@pytest.mark.parametrize(
    "failure,status",
    [
        (httpx.ReadTimeout, 504),
        (httpx.ConnectError, 502),
        (429, 429),
        (500, 502),
        (200, 422),
    ],
)
def test_provider(api, monkeypatch, failure, status):
    async def post(*args, **kwargs):
        if isinstance(failure, type):
            raise failure("private details")
        return httpx.Response(
            failure, json={}, request=httpx.Request("POST", "https://example.com")
        )

    monkeypatch.setattr(httpx.AsyncClient, "post", post)
    r = upload(api, audio())
    assert r.status_code == status and "private details" not in r.text


def test_transcript_is_inert_and_speech_is_owned(chat, url, monkeypatch):
    calls = []

    async def provider(endpoint, **kwargs):
        calls.append(kwargs)
        return {
            "transcript": "yes",
            "language_code": "en-IN",
            "language_probability": 0.5,
            "audios": [base64.b64encode(audio()).decode()],
        }

    monkeypatch.setattr(voice, "provider", provider)
    chat("Order Mysore Masala Dosa")
    before = chat.state()
    for _ in range(2):
        reply = upload(chat.h, audio())
        assert reply.json()["text"] == "yes" and reply.json()["warnings"]
    assert chat.state() == before
    body = dict(
        conversation_id=before["conversation_id"],
        message_id=before["messages"][-1]["id"],
    )
    assert (
        chat.h.post(speech, json=body, headers=headers(token(url))).status_code == 404
    )
    assert chat.h.post(speech, json=body).content == audio()
    assert before["conversation_id"] not in calls[-1]["json"]["text"]
    assert not chat.h.get("/api/orders").json()
    chat("Do not order")
    assert not chat.h.get("/api/orders").json()
    chat("Order Mysore Masala Dosa")
    chat("yes", "reviewed")
    assert (
        chat.h.post(
            chat.path + "/messages", json={"text": "yes", "message_id": "reviewed"}
        ).status_code
        == 409
    )
    assert len(chat.h.get("/api/orders").json()) == 1


@pytest.mark.parametrize(
    ("original", "translation"),
    [
        ("दूसरा वाला", "first one"),
        ("no peanuts", "peanuts"),
        ("under 300", "under 500"),
        ("make it two", "make it 3"),
    ],
)
def test_unsafe_translation(original, translation):
    with pytest.raises(Error) as exc:
        reconcile(
            Turn(original=original, normalized=translation, language="hi", id="t"),
            Plan(intent="discover"),
            Plan(intent="discover"),
        )
    assert exc.value.code == "LANGUAGE_CONFLICT"
