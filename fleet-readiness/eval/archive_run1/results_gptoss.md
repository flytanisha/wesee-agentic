# Evaluation results

- Model: `groq/openai/gpt-oss-120b`
- Date (UTC): 2026-10-30 07:43
- Runs scored: 10 (first attempt of each run)

| Asset | Time (s) | Status (got / expected) | Items | Shortages | Escalation | Traceable | Hand-offs |
|---|---|---|---|---|---|---|---|
| A1 | 98.0 | READY / READY | yes | yes | yes | 4/4 | yes |
| A1 | 82.7 | READY / READY | yes | yes | yes | 4/4 | yes |
| A2 | None | None / NOT_READY | NO | NO | NO | 0/0 | NO |
| A2 | 93.2 | None / NOT_READY | NO | NO | NO | 0/0 | yes |
| A3 | 65.9 | NOT_READY / NOT_READY | yes | yes | yes | 4/4 | yes |
| A3 | 73.1 | NOT_READY / NOT_READY | yes | yes | yes | 4/4 | yes |
| A4 | 112.4 | CONDITIONAL / CONDITIONAL | yes | yes | yes | 4/4 | yes |
| A4 | 63.8 | None / CONDITIONAL | NO | NO | NO | 0/0 | yes |
| A5 | 52.9 | None / NOT_DETERMINED | NO | NO | NO | 0/0 | yes |
| A5 | 60.7 | None / NOT_DETERMINED | NO | NO | NO | 1/1 | yes |

## Aggregate (first attempts)

- runs: 10
- report_produced: 5/10
- time_mean_s: 86.4
- time_median_s: 82.7
- time_max_s: 112.4
- status_correct: 5/10
- items_correct: 5/10
- shortages_correct: 5/10
- all_correct: 5/10
- traceable_pct: 100.0
- statements: 21
- escalation_correct: 5/10
- conflict_case_escalated: 0/2
- handoffs_visible: 9/10

## Aggregate (after one labelled retry of runs that produced no report)

- runs: 10
- report_produced: 7/10
- time_mean_s: 87.6
- time_median_s: 82.7
- time_max_s: 112.4
- status_correct: 7/10
- items_correct: 7/10
- shortages_correct: 7/10
- all_correct: 7/10
- traceable_pct: 100.0
- statements: 33
- escalation_correct: 7/10
- conflict_case_escalated: 0/2
- handoffs_visible: 9/10

## Notes

- Traceable statement = a report statement whose bracketed IDs include at least one ID and all of them exist in the data.
  It checks that the ID exists, not that the ID semantically supports the claim.
- Invalid (not in data) IDs cited: none
