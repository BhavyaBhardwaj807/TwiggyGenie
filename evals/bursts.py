"""Aggregate bursts without pretending per-burst percentiles can be averaged."""

import json
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from statistics import mean

root = Path(__file__).resolve().parent / "reports"
lines = [
    "# PostgreSQL burst profiles",
    "",
    "One Uvicorn worker. Each row pools counts across three independent bursts. Times are milliseconds. The p95 column gives the worst individual burst p95. Cold means an empty SQLAlchemy pool against an already running database. Only the account request starts cold. Each later phase uses the same newly authenticated users.",
    "",
    "Cohort | Users | Pool | Phase | Passed | Failures | Mean | Worst p95 | Max checkout | Max held | Max physical connect",
    "---|---|---|---|---|---|---|---|---|---|---",
]
for mode in ("before", "after"):
    path = sorted(root.glob("pressure-" + mode + "-*.json"))[-1]
    data = json.loads(path.read_text(encoding="utf8"))
    groups = defaultdict(list)
    for row in data:
        groups[row["n"], row["warm"], row["step"]].append(row)
    for (n, warm, step), rows in groups.items():
        count = sum((Counter(r["counts"]) for r in rows), Counter())
        ok = count.pop("ok", 0)

        def peak(key):
            return max(
                (r["stats"].get(key, {}).get("maximum", 0) for r in rows), default=0
            )

        lines.append(
            " | ".join(
                map(
                    str,
                    [
                        mode,
                        n,
                        "warm" if warm else "cold",
                        step,
                        f"{ok}/{len(rows) * n}",
                        dict(count),
                        round(mean(r["latency"]["mean"] for r in rows), 2),
                        max(r["latency"]["p95"] for r in rows),
                        peak("checkout"),
                        peak("held"),
                        peak("physical"),
                    ],
                )
            )
        )
    lines += [
        "",
        f"[{mode} raw profile]({path.name})",
        "",
        "Cohort | Users | Pool | Phase | Passed | Failures | Mean | Worst p95 | Max checkout | Max held | Max physical connect",
        "---|---|---|---|---|---|---|---|---|---|---",
    ]
    print(
        mode,
        len(data),
        sum(d["counts"].get("ok", 0) for d in data),
        sum(d["n"] for d in data),
        max(d["outstanding"] for d in data),
    )
print("Writing burst summary")
(
    root / ("bursts-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%f") + ".md")
).write_text("\n".join(lines[:-2]), encoding="utf8")
