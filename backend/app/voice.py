"""Short, reviewed voice interactions. No access to commerce writes or vault."""

import asyncio
import base64
import re
import struct
import time
from collections import deque

import httpx
from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field, ValidationError
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile

from app.agent.api import history, identity
from app.agent.context import sensitive
from app.core.runtime import Error, cfg

voice = APIRouter(prefix="/api/voice", tags=["Voice"])
windows: dict[str, deque] = {}


class Transcript(BaseModel):
    text: str
    language: str | None
    language_probability: float | None
    model: str
    processing_ms: int
    warnings: list[str]


class Speech(BaseModel, extra="forbid"):
    conversation_id: str = Field(pattern=r"^[a-f0-9]{32}$")
    message_id: str = Field(pattern=r"^[\w-]{1,64}$")


async def bounded(req, user, limit):
    if (
        not cfg.voice_enabled
        or not cfg.sarvam_enabled
        or not cfg.sarvam_api_key.get_secret_value()
    ):
        raise Error("VOICE_UNAVAILABLE", 503)
    now = time.monotonic()
    for key in list(windows):
        if windows[key][-1] <= now - 60:
            del windows[key]
    bucket = windows.setdefault(user["id"], deque())
    while bucket and bucket[0] <= now - 60:
        bucket.popleft()
    if len(bucket) >= cfg.voice_per_minute:
        raise Error("RATE_LIMITED", 429)
    bucket.append(now)
    raw = bytearray()
    async for chunk in req.stream():
        if len(raw) + len(chunk) > limit:
            raise Error("VOICE_TOO_LARGE", 413)
        raw.extend(chunk)
    return bytes(raw)


def validate(data):
    # Canonical mono PCM16 WAV from the browser encoder. Reject extra chunks,
    # truncated samples and forged duration fields before contacting Sarvam.
    n = len(data) - 44
    if len(data) > cfg.voice_bytes or n > 32000 * cfg.voice_seconds:
        raise Error("VOICE_TOO_LARGE", 413)
    if (
        n < 3200
        or n % 2
        or struct.unpack("<4sI8sIHHIIHH4sI", data[:44])
        != (b"RIFF", n + 36, b"WAVEfmt ", 16, 1, 1, 16000, 32000, 2, 16, b"data", n)
    ):
        raise Error("INVALID_AUDIO", 422)
    if not any(abs(x[0]) > 32 for x in struct.iter_unpack("<h", data[44:])):
        raise Error("NO_SPEECH", 422)


async def provider(path, **kwargs):
    try:
        async with (
            asyncio.timeout(cfg.voice_timeout),
            httpx.AsyncClient(trust_env=False, timeout=cfg.voice_timeout) as client,
        ):
            r = await client.post(
                "https://api.sarvam.ai/" + path,
                headers={"api-subscription-key": cfg.sarvam_api_key.get_secret_value()},
                **kwargs,
            )
            if r.status_code == 429:
                raise Error("RATE_LIMITED", 429)
            r.raise_for_status()
            result = r.json()
            if isinstance(result, dict):
                return result
    except (httpx.TimeoutException, TimeoutError):
        raise Error("VOICE_TIMEOUT", 504) from None
    except (ValueError, httpx.HTTPError):
        pass
    raise Error("VOICE_UNAVAILABLE", 502)


@voice.post("/transcribe")
async def transcribe(
    req: Request, response: Response, user=Depends(identity)
) -> Transcript:
    body = await bounded(req, user, cfg.voice_bytes + 8192)

    async def receive():
        return {"type": "http.request", "body": body, "more_body": False}

    try:
        async with Request(req.scope, receive).form(max_files=1, max_fields=0) as form:
            file = form.get("file")
            if not isinstance(file, UploadFile):
                raise ValueError
            data = await file.read()
    except Exception:
        raise Error("INVALID_AUDIO", 422) from None
    validate(data)
    start = time.monotonic()
    obj = await provider(
        "speech-to-text",
        data=dict(model=cfg.sarvam_stt_model, language_code="unknown", mode="codemix"),
        files={"file": ("speech.wav", data, "audio/wav")},
    )
    elapsed = round(1000 * (time.monotonic() - start))
    response.headers["Server-Timing"] = f"stt;dur={elapsed}"
    response.headers["Cache-Control"] = "no-store"
    text = obj.get("transcript")
    if not isinstance(text, str) or not 0 < len(text.strip()) <= 1000:
        raise Error("NO_SPEECH", 422)
    if sensitive(text):
        raise Error("CREDENTIAL_IN_MESSAGE", 422)
    lang = obj.get("language_code")
    prob = obj.get("language_probability")
    if not isinstance(lang, str) or not re.fullmatch("[a-z]{2,3}-[A-Z]{2}", lang):
        lang = None
    if type(prob) not in (int, float) or not 0 <= prob <= 1:
        prob = None
    return Transcript(
        text=text.strip(),
        language=lang,
        language_probability=prob,
        model=cfg.sarvam_stt_model,
        processing_ms=elapsed,
        warnings=["CHECK_LANGUAGE"] if prob is not None and prob < 0.7 else [],
    )


def spoken(turn):
    # Never echo arbitrary reply, input, tool output, address or order references.
    hindi = turn["language"] != "en"

    def line(en, hi):
        return hi if hindi else en

    if turn.get("error"):
        return line("Please check the message on screen.", "स्क्रीन पर मैसेज देखें।")
    items = turn.get("recommendations", [])[:2]
    if items:
        names = []
        for x in items:
            d = x["dish"]
            if not re.fullmatch(r"[A-Za-z ()&'-]{1,70}", d["name"]):
                continue
            names.append(d["name"] + ", " + str(d["price"]) + line(" rupees", " रुपये"))
        if names:
            return (
                line("Here are some options. ", "ये विकल्प मिले। ")
                + ". ".join(names)
                + "."
            )
    if turn.get("order_id"):
        return line(
            "Check your simulated order on screen.", "अपना सिम्युलेटेड ऑर्डर स्क्रीन पर देखें।"
        )
    if turn["metrics"]["clarifications"]:
        return line(
            "I need more information. Please review the question.",
            "थोड़ी और जानकारी चाहिए। सवाल देखिए।",
        )
    if turn["intent"] == "remember":
        return line("Please check your preferences.", "अपनी पसंद देखिए।")
    return line(
        "Please review the details on screen before continuing.",
        "आगे बढ़ने से पहले स्क्रीन पर जानकारी जाँच लें।",
    )


@voice.post("/synthesize")
async def synthesize(req: Request, user=Depends(identity)):
    raw = await bounded(req, user, 1024)
    try:
        selection = Speech.model_validate_json(raw)
    except ValidationError:
        raise Error("INVALID_REQUEST", 422) from None
    state = await run_in_threadpool(history, selection.conversation_id, user)
    turn = next((m for m in state["messages"] if m["id"] == selection.message_id), None)
    if not turn:
        raise Error("MESSAGE_NOT_FOUND", 404)
    start = time.monotonic()
    obj = await provider(
        "text-to-speech",
        json=dict(
            text=spoken(turn),
            language_code="en-IN" if turn["language"] == "en" else "hi-IN",
            model=cfg.sarvam_tts_model,
            speaker=cfg.sarvam_speaker,
            speech_sample_rate=16000,
            output_audio_codec="wav",
        ),
    )
    try:
        audio = base64.b64decode(obj["audios"][0], validate=True)
        if (
            not 44 < len(audio) <= 2000000
            or audio[:4] != b"RIFF"
            or audio[8:12] != b"WAVE"
        ):
            raise ValueError
    except (ValueError, KeyError, IndexError, TypeError):
        raise Error("VOICE_UNAVAILABLE", 502) from None
    return Response(
        audio,
        media_type="audio/wav",
        headers={
            "Cache-Control": "private, no-store",
            "Server-Timing": f"tts;dur={round(1000 * (time.monotonic() - start))}",
        },
    )
