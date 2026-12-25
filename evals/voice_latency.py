"""Aggregate numeric observations from the synthetic evaluation and Playwright list log."""

import json
import math
import re
import statistics
import sys
from pathlib import Path


def distribution(values):
    ordered = sorted(values)
    if not ordered:
        return None
    return {
        "n": len(ordered),
        "median_ms": round(statistics.median(ordered), 1),
        "p95_ms": round(ordered[math.ceil(0.95 * len(ordered)) - 1], 1),
    }


def profile(rows, log):
    # Tool execution can be nested within context retrieval. Do not sum these spans.
    timings = {}
    for key in ("stt_ms", "translation_ms", "context_ms", "reasoning_ms", "mcp_ms"):
        timings[key] = distribution([r[key] for r in rows if r.get(key, 0) > 0])
    clips = [json.loads(m) for m in re.findall(r"^metrics (\[.*\])", log, re.M)]
    for key in ("conversion", "upload", "stt", "first", "visible", "done", "tts"):
        timings["browser_" + key] = distribution(
            [m[key] for run in clips for m in run if key in m]
        )
    timings["discovery_visible"] = distribution(
        [next(m["visible"] for m in run if "visible" in m) for run in clips]
    )
    timings["playable"] = distribution(
        [int(x) for x in re.findall(r"^playable (\d+)", log, re.M)]
    )
    timings["stop_to_review"] = distribution(
        [int(x) for x in re.findall(r"stop-to-review (\d+)", log)]
    )
    return timings


if __name__ == "__main__":
    rows = json.loads(Path(sys.argv[1]).read_bytes())["results"]
    log = Path(sys.argv[2]).read_text(encoding="utf-8-sig")
    print(json.dumps(profile(rows, log), indent=2))
