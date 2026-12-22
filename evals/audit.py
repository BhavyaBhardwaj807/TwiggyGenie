"""Scan local outputs without printing secrets or matching lines."""

import re
from pathlib import Path

from dotenv import dotenv_values

root = Path(__file__).resolve().parent.parent


def main():
    env = dotenv_values(root / "backend/.env")
    protected = [
        env[k].encode()
        for k in (
            "JWT_SECRET",
            "LLM_API_KEY",
            "SARVAM_API_KEY",
            "CONFIRMATION_ENCRYPTION_KEY",
        )
        if env.get(k)
    ]
    files = [
        p
        for d in ("evals/reports", "frontend/.next/static")
        for p in (root / d).rglob("*")
        if p.is_file()
    ]
    files.extend(root.glob("*.log"))
    if not files:
        raise SystemExit("No artifacts to inspect")
    failures = 0
    for p in files:
        b = p.read_bytes()
        if any(key in b for key in protected) or re.search(
            rb"eyJ[\w-]{12,}\.[\w-]{12,}\.[\w-]{16,}", b
        ):
            failures += 1
    print(len(files), "files checked.", failures, "potential secret exposures")
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
