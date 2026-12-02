# Evaluation results

- Model: `groq/openai/gpt-oss-120b`
- Date (UTC): 2026-11-03 11:49
- Runs scored: 10 (first attempt of each run)

| Asset | Time (s) | Status (got / expected) | Items | Shortages | Escalation | Traceable | Hand-offs |
|---|---|---|---|---|---|---|---|
| A1 | 34.8 | READY / READY | yes | yes | yes | 4/4 | yes |
| A1 | 35.3 | READY / READY | yes | yes | yes | 4/4 | yes |
| A2 | 29.0 | NOT_READY / NOT_READY | yes | yes | yes | 4/4 | yes |
| A2 | 35.1 | NOT_READY / NOT_READY | yes | yes | yes | 4/4 | yes |
| A3 | 26.2 | NOT_READY / NOT_READY | yes | yes | yes | 4/4 | yes |
| A3 | 30.3 | NOT_READY / NOT_READY | yes | yes | yes | 4/4 | yes |
| A4 | 32.4 | CONDITIONAL / CONDITIONAL | yes | yes | yes | 4/4 | yes |
| A4 | 36.4 | CONDITIONAL / CONDITIONAL | yes | yes | yes | 4/4 | yes |
| A5 | 30.6 | NOT_DETERMINED / NOT_DETERMINED | yes | yes | yes | 7/7 | yes |
| A5 | 39.4 | NOT_DETERMINED / NOT_DETERMINED | yes | yes | yes | 6/6 | yes |

## Aggregate (first attempts)

- runs: 10
- report_produced: 10/10
- platform_errors: 0
- time_mean_s: 33.0
- time_median_s: 33.6
- time_max_s: 39.4
- status_correct: 10/10
- items_correct: 10/10
- shortages_correct: 10/10
- all_correct: 10/10
- traceable_pct: 100.0
- statements: 45
- escalation_correct: 10/10
- conflict_case_escalated: 2/2
- handoffs_visible: 10/10

## Notes

- Traceable statement = a report statement whose bracketed IDs include at least one ID and all of them exist in the data.
  It checks that the ID exists, not that the ID semantically supports the claim.
- Invalid (not in data) IDs cited: none
