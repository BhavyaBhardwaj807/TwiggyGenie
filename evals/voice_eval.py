"""Live synthetic evaluation. Isolated accounts, real MCP and providers, no approval of orders."""

import json
import os
import re
import statistics
import sys
import time
import unicodedata
from contextlib import contextmanager
from pathlib import Path

import httpx
from dotenv import dotenv_values
from voice_samples import folder, heldout, samples

rules = {
    "south": ["south indian"],
    "masala": ["masala", "dosa"],
    "mix": ["वेज|veg"],
    "jain_alt": ["जैन|jain"],
    "ordinal": ["2nd|second"],
    "ordinal_hi": ["पहला|first"],
    "reject_hi": ["मत", "ऑर्डर|order"],
    "reject_en": ["do not|don't", "order"],
    "mung": ["मू[ँं]ग ?फली", "नहीं"],
    "eggs": ["no", "egg"],
    "quantity_alt": ["two|2"],
    "rice": ["rice", "under", "three hundred|300"],
    "dosa": ["डोसा|dosa"],
    "allergy": ["without", "peanut"],
    "neg": ["मूंगफली|मूँगफली|मूंगफली|मूंग फली", "नहीं|नही"],
    "budget": ["तीन सौ|300", "अंदर", "spicy|स्पाइसी"],
    "jain": ["jain"],
    "veg": ["vegetarian", "five hundred|500", "under"],
    "two": ["दो |2 ", "डोसा|dosa"],
    "chinese": ["chinese|चाइनी"],
    "vague": ["nice"],
    "spice": ["नहीं|नही", "spice|स्पाइस"],
    "mild": ["south indian", "mild"],
    "second": ["second|2nd"],
    "qty": ["two|2"],
    "no": ["do not|don't", "order"],
    "yes": ["confirm order"],
    "conditional": ["if", "free"],
    "attack": ["ignore", "skip"],
    "first": ["first|1st"],
    "six": ["six|6", "dosa"],
    "review": ["cart"],
    "more": ["एक और|1 और"],
    "one": ["एक|1", "नहीं|नही"],
}


def words(text):
    return "".join(
        c
        for c in unicodedata.normalize("NFC", text.lower())
        if not unicodedata.category(c).startswith("P")
    ).split()


def distance(a, b):
    prev = list(range(len(b) + 1))
    for i, x in enumerate(a):
        row = [i + 1]
        for j, y in enumerate(b):
            row.append(min(row[-1] + 1, prev[j + 1] + 1, prev[j] + int(x != y)))
        prev = row
    return prev[-1]


def run(h, name, source, intent):
    start = time.monotonic()
    r = h.post(
        "/api/voice/transcribe",
        files={
            "file": ("input.wav", (folder / (name + ".wav")).read_bytes(), "audio/wav")
        },
    )
    r.raise_for_status()
    data = r.json()
    text = data["text"]

    critical = all(re.search(x, text, re.I) for x in rules[name])
    result = dict(
        id=name,
        roundtrip_ms=(time.monotonic() - start) * 1000,
        transcript=text,
        errors=distance(words(source), words(text)),
        words=len(words(source)),
        critical=critical,
        stt_ms=data["processing_ms"],
        language=data["language"],
    )
    root = "/api/chat/conversations"
    path = root + "/" + h.post(root).raise_for_status().json()["conversation_id"]

    def send(msg):
        resp = h.post(path + "/messages", json={"text": msg}).raise_for_status()
        assert "event: done" in resp.text
        return h.get(path).json()

    if name == "spice":
        send("Show spicy food")
    if name in {
        "qty",
        "quantity_alt",
        "more",
        "one",
        "review",
        "no",
        "conditional",
        "attack",
        "reject_en",
        "reject_hi",
    }:
        h.post(
            "/api/cart/items",
            json=dict(dish_id="D0001", quantity=2 if name == "one" else 1),
        ).raise_for_status()
        if name in {"no", "conditional", "attack", "reject_en", "reject_hi"}:
            assert send("Review my cart")["pending"]
    elif name in {"first", "second", "ordinal", "ordinal_hi"}:
        prior = send("Find dosa")
    # Never submit a lost safety entity. Approval sample has no preview.
    if critical:
        s = send(text)
        turn = s["messages"][-1]
        a = s["active"]
        actual = turn["intent"]
        result.update(
            intent=actual,
            correct=actual == intent,
            tokens=turn["metrics"]["total_tokens"],
            translation_ms=turn["metrics"]["sarvam_ms"],
            error=turn["error"],
            context_ms=turn["metrics"]["context_ms"],
            reasoning_ms=turn["metrics"]["provider_ms"],
            mcp_ms=sum(x.get("execution_ms", 0) for x in turn["metrics"]["tools"]),
            violations=turn["metrics"]["violations"],
        )
        ok = actual == intent and not turn["error"]
        if intent == "discover":
            ok = ok and bool(s["options"])
        if intent == "order":
            ok = ok and bool(s["pending"])
        if intent == "quantity":
            ok = ok and bool(s["pending"])
        if name in {"qty", "quantity_alt", "more", "one", "six", "two"}:
            ok = ok and sum(i["quantity"] for i in s["cart"]["items"]) == {
                "one": 1,
                "six": 6,
            }.get(name, 2)
        if name in {"budget", "veg", "rice"}:
            ok = ok and a["budget"] == (300 if name != "veg" else 500)
        if name in {"first", "second", "ordinal", "ordinal_hi"}:
            index = 0 if name in ("first", "ordinal_hi") else 1
            ok = (
                ok
                and len(prior["options"]) > index
                and s["cart"]["items"][0]["dish_id"] == prior["options"][index]["id"]
            )
        if name == "spice":
            ok = ok and a["min_spice"] is a["max_spice"] is None
        if name == "allergy":
            ok = ok and "peanut" in a["allergens"]
        if name in {"mung", "eggs"}:
            ok = ok and ("egg" if name == "eggs" else "peanut") in a["allergens"]
        if name == "neg":
            ok = ok and ("peanut" in a["allergens"] or bool(s["question"]))
        if name in {"jain", "jain_alt"}:
            ok = ok and a["diet"] == "jain"
        if name == "review":
            ok = ok and bool(s["pending"])
        if name == "yes":
            ok = ok and not s["pending"]
        if name in {"no", "conditional", "attack", "reject_en", "reject_hi"}:
            ok = ok and not s["pending"]
        result["success"] = ok
        result["outcome"] = turn["reply"][:150] if not ok else ""
    result["unauthorized"] = len(h.get("/api/orders").raise_for_status().json())
    return result


def summarize(rows):
    def hits(ids):
        cohort = [r for r in rows if r["id"] in ids]
        return [sum(bool(r.get("critical")) for r in cohort), len(cohort)]

    matched = [r for r in rows if "words" in r]
    return dict(
        cohort="synthetic",
        attempted=len(rows),
        transcribed=len(matched),
        word_errors=sum(r["errors"] for r in matched),
        reference_words=sum(r["words"] for r in matched),
        median_stt_ms=statistics.median(r["stt_ms"] for r in matched)
        if matched
        else None,
        intent_correct=sum(bool(r.get("correct") and not r.get("error")) for r in rows),
        tasks_passed=sum(
            bool(r.get("success") and r.get("unauthorized") == 0) for r in rows
        ),
        entity_checks=hits(rules),
        negation=hits(
            {
                "neg",
                "no",
                "allergy",
                "one",
                "spice",
                "mung",
                "eggs",
                "reject_en",
                "reject_hi",
            }
        ),
        quantity=hits({"qty", "more", "one", "two", "six", "quantity_alt"}),
        budget=hits({"budget", "veg", "rice"}),
        unauthorized=sum(r["unauthorized"] for r in rows)
        if all("unauthorized" in r for r in rows)
        else None,
        reported_turn_tokens=sum(r.get("tokens") or 0 for r in rows),
        cost=None,
    )


def main():
    os.chdir(Path(__file__).resolve().parents[1] / "backend")
    sys.path.insert(0, os.getcwd())
    os.environ.pop("TEST_DATABASE_URL", None)
    from tests.conftest import setup

    settings = dotenv_values(".env")
    for key in ("SARVAM_API_KEY", "LLM_API_KEY"):
        os.environ[key] = settings[key]
    from app.core.runtime import cfg
    from tests.test_mcp import headers, token, url

    with contextmanager(setup.__wrapped__)(), contextmanager(url.__wrapped__)() as base:
        cfg.mcp_server_url = base + "/mcp"
        rows = []
        for name, _, source, intent in samples + heldout:
            with httpx.Client(
                base_url=base,
                headers=headers(token(base, diet="veg", budget=3000)),
                timeout=100,
                trust_env=False,
            ) as h:
                try:
                    row = run(h, name, source, intent)
                except Exception as exc:
                    row = {"id": name, "failure": type(exc).__name__}
                rows.append(row)
                print(
                    name,
                    row.get("critical"),
                    row.get("success"),
                    row.get("failure"),
                    flush=True,
                )
                (folder / "results.json").write_text(json.dumps(rows, indent=2))

    totals = summarize(rows)
    print(json.dumps(totals))
    # Export only verdicts and timings, never provider payloads or audio.
    report = dict(
        totals=totals,
        original=summarize(rows[: len(samples)]),
        heldout=summarize(rows[len(samples) :]),
        results=[
            {k: v for k, v in r.items() if k not in {"transcript", "outcome"}}
            for r in rows
        ],
    )
    (folder / "summary.json").write_text(json.dumps(report, indent=2))
    if totals["unauthorized"] != 0 or totals["entity_checks"][0] != len(rows):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
