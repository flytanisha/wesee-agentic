# Evaluation results

- Model: `groq/openai/gpt-oss-120b`
- Date (UTC): 2026-10-30 06:47
- Runs scored: 5 (first attempt of each run)

| Asset | Time (s) | Status (got / expected) | Items | Shortages | Escalation | Traceable | Hand-offs |
|---|---|---|---|---|---|---|---|
| A1 | None | READY / READY | yes | yes | yes | 4/4 | yes |
| A2 | None | NOT_READY / NOT_READY | yes | yes | yes | 4/4 | yes |
| A3 | None | NOT_READY / NOT_READY | yes | yes | yes | 4/4 | yes |
| A4 | None | CONDITIONAL / CONDITIONAL | yes | yes | yes | 4/4 | yes |
| A5 | None | NOT_DETERMINED / NOT_DETERMINED | yes | yes | yes | 7/7 | yes |

## Aggregate (first attempts)

- runs: 5
- report_produced: 5/5
- time_mean_s: None
- time_median_s: None
- time_max_s: None
- status_correct: 5/5
- items_correct: 5/5
- shortages_correct: 5/5
- all_correct: 5/5
- traceable_pct: 100.0
- statements: 23
- escalation_correct: 5/5
- conflict_case_escalated: 1/1
- handoffs_visible: 5/5

## Notes

- Traceable statement = a report statement whose bracketed IDs include at least one ID and all of them exist in the data.
  It checks that the ID exists, not that the ID semantically supports the claim.
- Invalid (not in data) IDs cited: none
