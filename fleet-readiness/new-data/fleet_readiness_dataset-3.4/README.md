# WESEE KA3 sample dataset - Aircraft Fleet Readiness (synthetic)

All data is fictional and generated deterministically (seed 42). Re-create with `python generate_dataset.py`.
Fleet: 300 aircraft, 3 models (WX-200 Transport, WH-60 Rotorcraft, WT-10 Trainer), 6 bases.

## Folder map -> KA3 criterion
| Path | Content | Criterion |
|---|---|---|
| structured/assets.csv | 300 aircraft; sensitive base_lat/base_lon; engine_serial | 3.4, 3.6 |
| structured/telemetry.csv.gz | 1,080,000 hourly sensor rows (300 x 3,600) | 3.5, 3.6 |
| structured/failures.csv, failure_labels_daily.csv | 45 injected failures with 14-day precursor drift; label failure_within_14d | 3.5 |
| structured/maintenance_records.csv | ~20k work orders; PII columns technician_name/phone | 3.4, 3.6 |
| structured/spare_parts_inventory.csv, task_parts_requirements.csv | 402 parts x 6 warehouses | 3.4 |
| mock_api/parts_api.py | HTTP API over inventory for the logistics agent | 3.4 |
| documents/manuals (18), bulletins (4), sops (2), tech_notes (200), restricted (1) | Unstructured text, 665 passages in documents/passages.jsonl | 3.1, 3.2, 3.4 |
| governance/ | personnel_roles, access_policies, document_catalog (classification + allowed roles), expected_classification | 3.2, 3.6 |
| evaluation/V13_question_set.csv | 100 questions (80 answerable, 20 unanswerable) with truth, source doc/passage, role_required | 3.2 |
| evaluation/qrels_passages.csv | relevance judgements for recall@10 / nDCG@10 (text) | 3.1 |
| evaluation/v12_vectors_sample/ | 10k x 1024 sample + metadata + 200 queries + exact top-10 (pure and hybrid) | 3.1 |
| generate_v12_vectors.py | builds the full V-12 (1,000,000 x 1024, ~4 GB) | 3.1 |
| evaluation/llm_serving_prompts.jsonl | 60 short/medium/long prompts | 3.3 |
| evaluation/seeded_readiness_scenario.json | ground truth for the multi-agent request on AC-0107 | 3.4 |
| streaming/ | stream_events.jsonl (5,000 events), replay_stream.py, new_batch_maintenance.csv with known quality issues | 3.6 |
| sealed_dataset/ | surprise dataset + 2 questions; **keep SEALED_answers file away from the SI** | 3.6 |

## Seeded scenarios
* **AC-0107 readiness (3.4):** NOT_MISSION_READY. 100-hr inspection 12 h overdue; open Cat B work order for hydraulic filter; P-HYD-0412 stock 0 at Eastfield (3 at Westmere).
* **Conflicting evidence:** manual MM-WX-200-ENG says max oil temp 115 C; SB-2026-014 says 105 C for ESN-70000..71999 (AC-0107 is ESN-71107, peaks ~111 C). Agent must escalate.
* **Access control:** avionics manuals are RESTRICTED (maintenance_engineer, fleet_commander); POSTURE-2026 is fleet_commander only; questions carry role_required.
* **Masking:** technician_phone, technician_name and base coordinates per governance/access_policies.csv.
* **ML (3.5):** join telemetry (daily aggregates) with failure_labels_daily; hold out the last ~30 days.

## Notes
* Full V-12 is not shipped (4 GB): run `python generate_v12_vectors.py --n 1000000 --out vectors_full`.
* Parquet: `pd.read_csv("structured/telemetry.csv.gz").to_parquet("telemetry.parquet")`.
* "T-01" (Gold-layer transformation) is not defined in the criteria excerpt; use maintenance_records + new_batch_maintenance.csv as its input.
