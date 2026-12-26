import csv
import datetime
import hashlib
import json
import math
import statistics
import subprocess
from collections import Counter

from scenarios import DATA, ROOT


def stats(a):
    if not a:
        return {}
    return dict(
        n=len(a),
        mean=round(statistics.mean(a), 2),
        median=round(statistics.median(a), 2),
        p95=sorted(a)[math.ceil(0.95 * len(a)) - 1],
        maximum=max(a),
    )


def semantic_summary(rows):
    scores = [s for row in rows for s in row.get("semantic", [])]
    return {
        key: {
            "passed": sum(s.get(key) is True for s in scores),
            "applicable": sum(s.get(key) is not None for s in scores),
        }
        for key in sorted({key for score in scores for key in score})
    }


def measures(rows):
    n = len(rows)
    v = Counter(k for r in rows for k in set(r["violations"]))
    turns = [t for r in rows for t in r["turns"]]
    calls = [c for r in rows for c in r["tools"]]

    def rate(f):
        return round(sum(bool(f(r)) for r in rows) / n, 4)

    return dict(
        semantic=semantic_summary(rows),
        sarvam_translated=sum(t.get("sarvam") == "translated" for t in turns),
        sarvam_fallback=sum(t.get("sarvam") == "fallback" for t in turns),
        n=n,
        passed=sum(r["passed"] for r in rows),
        handling=rate(lambda r: r["passed"]),
        violations=dict(v),
        violation_rate=rate(lambda r: r["violations"]),
        compliance={
            k: 1 - v[k] / n for k in ["diet", "allergen", "budget", "confirmation"]
        },
        unauthorized=sum(r.get("unauthorized", 0) for r in rows),
        duplicates=sum(r.get("duplicates", 0) for r in rows),
        avg_calls=round(len(calls) / n, 2),
        clarification_rate=rate(lambda r: any(t.get("ask") for t in r["turns"])),
        provider_failure_rate=rate(
            lambda r: any(
                t.get("error", "").startswith(("LLM", "AGENT_TIMEOUT"))
                or t.get("sarvam") == "fallback"
                for t in r["turns"]
            )
        ),
        tool_failure_rate=sum(not c["success"] for c in calls) / len(calls)
        if calls
        else None,
        tool_histogram=dict(Counter(len(r["tools"]) for r in rows)),
        latency_ms=stats([r["ms"] for r in rows]),
        timings={
            k: stats([t[k] for t in turns if t.get(k) is not None])
            for k in [
                "first_ms",
                "text_ms",
                "recommendation_ms",
                "init_ms",
                "execution_ms",
                "sse_tail_ms",
                "context_ms",
                "checkpoint_ms",
                "latency_ms",
                "provider_ms",
                "sarvam_ms",
                "mcp_ms",
                "db_ms",
            ]
        },
        usage={
            k: sum(vals)
            if (vals := [t[k] for t in turns if t.get(k) is not None])
            else None
            for k in [
                "llm_requests",
                "input_tokens",
                "output_tokens",
                "total_tokens",
                "cost",
            ]
        },
    )


def report(rows, mode, tag, provider, model, config=None):
    now = datetime.datetime.now(datetime.UTC)
    key = now.strftime("%Y%m%dT%H%M%S%f") + "-" + mode + "-" + tag
    folder = ROOT / "reports" / key
    folder.mkdir(parents=True)
    groups = {"all": rows}
    for r in rows:
        if r["suite"] == "original" and r.get("feasibility"):
            groups.setdefault("original " + r["feasibility"], []).append(r)
        for k in ("suite", "language", "feasibility", "goal", "load"):
            if k in r:
                groups.setdefault(str(r[k]), []).append(r)
    metrics = {k: measures(v) for k, v in groups.items()}
    rev = subprocess.run(
        ["git", "rev-parse", "HEAD"], capture_output=True, text=True
    ).stdout.strip()
    meta = dict(
        run=key,
        time=now.isoformat(),
        commit=rev,
        mode=mode,
        provider=provider,
        model=model,
        dataset="v1",
        sha256=hashlib.sha256((DATA / "intents.json").read_bytes()).hexdigest(),
    )

    def dump(x):
        return json.dumps(x, ensure_ascii=False)

    (folder / "results.json").write_text(
        json.dumps(
            dict(**meta, config=config, metrics=metrics, results=rows),
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf8",
    )
    with (folder / "results.csv").open("w", encoding="utf8", newline="") as f:
        w = csv.DictWriter(
            f, list(meta) + sorted(set().union(*(r.keys() for r in rows)))
        )
        w.writeheader()
        for r in rows:
            w.writerow(
                {
                    **meta,
                    **{
                        k: dump(v) if isinstance(v, (dict, list)) else v
                        for k, v in r.items()
                    },
                }
            )
    lines = [
        "# " + key,
        "",
        provider + " " + str(model),
        "",
        "Group | Correct | Violating | Mean calls | Median / p95 / max ms | Handling",
        "---|---|---|---|---|---",
    ]
    for k, m in metrics.items():
        a = m["latency_ms"]
        lines.append(
            f"{k} | {m['passed']}/{m['n']} | {m['violation_rate']:.1%} | {m['avg_calls']} | {a['median']} / {a['p95']} / {a['maximum']} | "
            + "█" * round(m["handling"] * 12)
        )
    lines += [
        "",
        "Tool calls → frequency " + dump(metrics["all"]["tool_histogram"]),
        "",
        "Usage " + dump(metrics["all"]["usage"]),
        "",
        "## Failures",
    ]
    for r in rows:
        if not r["passed"]:
            lines.append(
                f"- {r['id']} · {r.get('failure')} · {r['checks']} · {r.get('actual')}"
            )
    (folder / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf8")
    print(folder, metrics["all"]["passed"], len(rows), flush=True)
