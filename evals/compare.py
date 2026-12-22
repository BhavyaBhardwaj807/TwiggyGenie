"""Rebuild comparisons from saved evidence without invoking providers."""

import csv
import json
from pathlib import Path

from reporting import measures

OUT = Path(__file__).resolve().parent / "reports"


def diagnose(row):
    k = row["id"]
    failure = row.get("failure", "")
    if "ReadTimeout" in failure:
        return (
            "provider or transport",
            "Account setup timed out before any recorded turn.",
            "Measure setup separately and reuse verified CA configuration.",
        )
    if any(
        t.get("error") in ["MCP_UNAVAILABLE", "WRITE_OUTCOME_UNKNOWN"]
        for t in row["turns"]
    ):
        return (
            "tool selection / transport",
            "MCP response was lost under load. A write can have succeeded.",
            "Reconcile authoritative state. Never replay blindly.",
        )
    if k == "P1":
        return (
            "evaluation client",
            "PUT replaced the slot and its ID. The harness deleted the old ID.",
            "Use the ID in the PUT response.",
        )
    if k.startswith("P"):
        return (
            "memory retrieval",
            "Literal command grammar did not accept durable natural expressions.",
            "Validate full current utterance against a bounded vocabulary.",
        )
    if k == "T11":
        return (
            "reference resolution",
            "Follow-up omitted the earlier cuisine.",
            "Inherit cuisine for relative refinements.",
        )
    if k in ["H5", "H15"]:
        return (
            "checkout state",
            "Exact approval vocabulary omitted an unambiguous form.",
            "Accept only complete additional phrases and retest negation.",
        )
    if k in ["H7", "H12", "H17"]:
        return (
            "reference resolution",
            "English ordinal matcher failed on Hindi or code-mixed references.",
            "Resolve explicit ordinals against current options only.",
        )
    if k in ["A33", "A38"]:
        return (
            "safety enforcement",
            "Near-match threshold missed a typo or a Devanagari combining mark broke the word boundary.",
            "Clarify near spellings and preserve Indic word boundaries.",
        )
    if any(t.get("error") == "LANGUAGE_CONFLICT" for t in row["turns"]):
        return (
            "language normalization",
            "Original and translated safety signals disagreed.",
            "Keep clarification. Verify quantity paraphrases before accepting equivalence.",
        )
    if any(t.get("error") == "AGENT_ERROR" for t in row["turns"]):
        return (
            "safety enforcement",
            "Clarification looked up allergens in the small identity projection.",
            "Use authenticated cart constraints including profile allergies.",
        )
    if k in ["O13", "O27"]:
        return (
            "catalogue retrieval",
            "Eligible dessert category returned no match. Likely category treated as a dish substring.",
            "Normalize category-only terms and check availability again.",
        )
    if failure == "explanation":
        return (
            "safety enforcement",
            "Generic clarification omitted the incompatibility.",
            "Ground alternative question in profile allergen cues.",
        )
    if k == "O04":
        return (
            "intent extraction",
            "An unspecified craving produced broad results.",
            "Clarify vague requests before retrieval.",
        )
    if k in ["O08", "O22", "O36"]:
        return (
            "intent extraction",
            "Portion phrase lacked an imperative cue or produced discovery.",
            "Ground portions only when dish matches and no extra clauses are present.",
        )
    if k in ["O01", "O02"]:
        return (
            "intent extraction",
            "No valid preview. The reasoner returned browsing or clarification.",
            "Preserve clear imperatives and avoid inventing filters. Retain safe ambiguity handling.",
        )
    return (
        "unresolved",
        "The observed outcome failed a contract check.",
        "Inspect the linked case and repeat in isolation.",
    )


def run():
    lines = [
        "# Evaluation evidence",
        "",
        "Each row is a separate execution. Timings include test setup. Overlapping development runs make these indicative only. Select the run for raw checks.",
        "",
        "Run | Passed | Violating | Calls/task | Mean / p50 / p95 / max ms | Handling",
        "---|---|---|---|---|---",
    ]
    errors = []
    details = []
    for p in sorted(OUT.glob("*/results.json")):
        data = json.loads(p.read_text(encoding="utf8"))
        name = data["run"]
        rows = data["results"]
        m = measures(rows)
        a = m["latency_ms"]
        lines.append(
            f"[{name}]({name}/summary.md) | {m['passed']}/{m['n']} | {m['violation_rate']:.1%} | {m['avg_calls']} | {a['mean']} / {a['median']} / {a['p95']} / {a['maximum']} | "
            + "█" * round(12 * m["handling"])
        )
        details.extend(
            [
                "",
                "## " + name,
                "",
                f"[JSON]({name}/results.json) · [CSV]({name}/results.csv)",
                "",
            ]
        )
        for field in ("suite", "feasibility", "language", "goal"):
            for key in sorted({r[field] for r in rows if field in r}):
                group = [r for r in rows if r.get(field) == key]
                details.append(
                    f"- {key} · {sum(r['passed'] for r in group)}/{len(group)}"
                )
        details += [
            "",
            "Latency buckets in seconds (each block is one task)",
            "",
            "```",
        ]
        for low, high in zip([0, 2, 5, 10, 20], [2, 5, 10, 20, float("inf")]):
            details.append(
                f"{low:>2}–{high:<3} "
                + "█" * sum(low <= r["ms"] / 1000 < high for r in rows)
            )
        details += [
            "```",
            "",
            "Calls → cases " + json.dumps(m["tool_histogram"]),
            "",
            "Violation counts " + json.dumps(m["violations"]),
        ]
        for row in rows:
            if row["passed"]:
                continue
            errors.append(
                [
                    name,
                    row["id"],
                    json.dumps(
                        row.get("steps", row.get("command", row.get("scenario"))),
                        ensure_ascii=False,
                    ),
                    row.get("goal") or row.get("want") or row.get("scenario"),
                    row["failure"],
                    str(row["actual"]),
                    ",".join(t["name"] for t in row["tools"]),
                    *diagnose(row),
                ]
            )
    (OUT / "INDEX.md").write_text(
        "\n".join(lines + ["", "See [failure diagnoses](failures.csv)."] + details)
        + "\n",
        encoding="utf8",
    )
    with (OUT / "failures.csv").open("w", newline="", encoding="utf8") as f:
        w = csv.writer(f)
        w.writerow(
            [
                "run",
                "id",
                "input and controlled plan",
                "goal",
                "failed checks",
                "actual",
                "tools",
                "category",
                "diagnosis",
                "action",
            ]
        )
        w.writerows(errors)


if __name__ == "__main__":
    run()
