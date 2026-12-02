# Evaluation results

- Model: `groq/openai/gpt-oss-120b`
- Date (UTC): 2026-10-30 10:17
- Runs scored: 20 (first attempt of each run)

| Asset | Time (s) | Status (got / expected) | Items | Shortages | Escalation | Traceable | Hand-offs |
|---|---|---|---|---|---|---|---|
| A1 | None | READY / READY | yes | yes | yes | 4/4 | yes |
| A1 | None | READY / READY | yes | yes | yes | 4/4 | yes |
| A1 | None | READY / READY | yes | yes | yes | 4/4 | yes |
| A2 | None | NOT_READY / NOT_READY | yes | yes | yes | 4/4 | yes |
| A2 | None | None / NOT_READY | NO | NO | NO | 0/0 | NO |
| A2 | None | NOT_READY / NOT_READY | yes | yes | yes | 4/4 | yes |
| A2 | None | None / NOT_READY | NO | NO | NO | 0/0 | yes |
| A2 | None | NOT_READY / NOT_READY | yes | yes | yes | 4/4 | yes |
| A3 | None | NOT_READY / NOT_READY | yes | yes | yes | 4/4 | yes |
| A3 | None | NOT_READY / NOT_READY | yes | yes | yes | 4/4 | yes |
| A3 | None | NOT_READY / NOT_READY | yes | yes | yes | 4/4 | yes |
| A4 | None | CONDITIONAL / CONDITIONAL | yes | yes | yes | 4/4 | yes |
| A4 | None | CONDITIONAL / CONDITIONAL | yes | yes | yes | 4/4 | yes |
| A4 | None | CONDITIONAL / CONDITIONAL | yes | yes | yes | 4/4 | yes |
| A4 | None | None / CONDITIONAL | NO | NO | NO | 0/0 | NO |
| A5 | None | NOT_DETERMINED / NOT_DETERMINED | yes | yes | yes | 6/7 | yes |
| A5 | None | NOT_DETERMINED / NOT_DETERMINED | yes | yes | yes | 7/7 | yes |
| A5 | None | NOT_DETERMINED / NOT_DETERMINED | yes | yes | yes | 7/7 | yes |
| A5 | None | None / NOT_DETERMINED | NO | NO | NO | 0/0 | yes |
| A5 | None | NOT_DETERMINED / NOT_DETERMINED | yes | yes | yes | 7/7 | yes |

## Aggregate (first attempts)

- runs: 20
- report_produced: 16/20
- platform_errors: 2
- time_mean_s: None
- time_median_s: None
- time_max_s: None
- status_correct: 16/20
- items_correct: 16/20
- shortages_correct: 16/20
- all_correct: 16/20
- traceable_pct: 98.7
- statements: 76
- escalation_correct: 16/20
- conflict_case_escalated: 4/5
- handoffs_visible: 18/20

## Notes

- Traceable statement = a report statement whose bracketed IDs include at least one ID and all of them exist in the data.
  It checks that the ID exists, not that the ID semantically supports the claim.
- Invalid (not in data) IDs cited: none
