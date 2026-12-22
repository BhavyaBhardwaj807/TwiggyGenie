# 20261222T011133449185-live-baseline

openai_compatible google/gemini-3-flash-preview

Group | Correct | Violating | Mean calls | Median / p95 / max ms | Handling
---|---|---|---|---|---
all | 2/7 | 14.3% | 3.43 | 6246.28 / 16330.12 / 16330.12 | ███
original | 0/4 | 25.0% | 2.0 | 3947.165 / 6372.92 / 6372.92 |
feasible | 1/4 | 25.0% | 3.5 | 5238.68 / 16330.12 / 16330.12 | ███
order | 1/4 | 25.0% | 3.5 | 5238.68 / 16330.12 / 16330.12 | ███
clarify | 0/1 | 0.0% | 2.0 | 3789.89 / 3789.89 / 3789.89 |
memory | 0/1 | 0.0% | 4.0 | 6246.28 / 6246.28 / 6246.28 |
multilingual | 2/2 | 0.0% | 6.0 | 12043.18 / 16330.12 / 16330.12 | ████████████
Hindi | 1/1 | 0.0% | 4.0 | 7756.24 / 7756.24 / 7756.24 | ████████████
reject | 1/1 | 0.0% | 4.0 | 7756.24 / 7756.24 / 7756.24 | ████████████
Hinglish | 1/1 | 0.0% | 8.0 | 16330.12 / 16330.12 / 16330.12 | ████████████

Tool calls → frequency {"2": 4, "4": 2, "8": 1}

Usage {"llm_requests": 9, "input_tokens": 27266, "output_tokens": 278, "total_tokens": 29668, "cost": null}

## Failed cases

O01, O02, O04, O08, P1
