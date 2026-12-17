# 05 Data model

Source of truth: **ERD-1** in the approved SDD (Chapter 3, Section 3.4.4, Figure "ERD-1"; draw.io file
`reference/design/HumanTwin_Diagrams_v23.drawio`, page "09 ERD-1 ERD"; table groups in SRS Table 3-26).
Implement it in PostgreSQL 18 with SQLAlchemy 2 models and Alembic migrations.

Conventions: `snake_case` tables and columns; UUID primary keys (`uuid` type) unless stated; every personal table has
`created_at`, `updated_at`; timestamps `timestamptz` in UTC; units always stored explicitly; enums as PostgreSQL enums or
check constraints. Corrections never update in place silently: keep the previous row (soft-replace with `replaced_by`
or a history table) so history is preserved (FR17).

## ERD-1 tables (approved)

### Profile group
| Table | Columns |
|---|---|
| `user` | user_id PK, name, email (unique), password_hash, date_of_birth, gender, height_cm |
| `health_profile` | profile_id PK, user_id FK (unique), budget, location |
| `allergy` | allergy_id PK, profile_id FK, allergen |
| `health_condition` | condition_id PK, profile_id FK, name |
| `goal` | goal_id PK, profile_id FK, goal_type, target_value, effective_date |
| `preference` | preference_id PK, profile_id FK, type, value, is_mandatory (mandatory rules block; others only rank) |
| `lab_result` | lab_result_id PK, profile_id FK, test_name, value, unit, test_date |

### Meals
| Table | Columns |
|---|---|
| `meal` | meal_id PK, user_id FK, meal_time, entry_time, source (manual / photo), confirmation_status |
| `food_item` | food_item_id PK, meal_id FK, food_id FK, quantity, unit, estimated_grams, confirmed_grams, confidence_score, confirmation_status |

### Daily records and medication
| Table | Columns |
|---|---|
| `daily_record` | record_id PK, user_id FK, record_type (activity, exercise, steps, sleep, weight, energy, symptom, stress, routine...), value, unit, event_time, entry_time, source, confirmation_status, is_estimated, estimation_method |
| `medication` | medication_id PK, user_id FK, drug_id FK (nullable until matched), drug_name, formulation, strength, schedule, food_instructions, start_date, end_date, matching_status, entry_time, source |
| `drug` | drug_id PK (RxNorm id in the ERD; MVP stores the KG drug id until RxNorm is loaded), standard_name |

### Digital twin
| Table | Columns |
|---|---|
| `digital_twin` | twin_id PK, user_id FK (unique), current_version |
| `twin_state` | state_id PK, twin_id FK, version, timestamp |
| `twin_state_source` | source_id PK, state_id FK, record_type, record_id |
| `meal_comparison` | comparison_id PK, state_id FK, original, alternative |

### Recommendations
| Table | Columns |
|---|---|
| `recommendation` | recommendation_id PK, user_id FK, state_id FK, status, explanation, withhold_reason, created_at |
| `recommended_item` | item_id PK, recommendation_id FK, catalogue_meal_id FK, rank |
| `agent_result` | agent_result_id PK, recommendation_id FK, role, status |
| `safety_check` | check_id PK, recommendation_id FK, check_type, result |
| `recommendation_evidence` | rec_evidence_id PK, recommendation_id FK, evidence_id FK |

### Feedback, review and sharing
| Table | Columns |
|---|---|
| `feedback` | feedback_id PK, user_id FK, recommendation_id FK, adherence_status (followed / partly / declined), reason, rating, comment, event_time |
| `professional_review` | review_id PK, recommendation_id FK (unique), dietitian_id FK, permission_id FK, decision (approve / revise / reject), reason, reviewed_at |
| `sharing_permission` | permission_id PK, user_id FK, dietitian_id FK, status, granted_at, revoked_at |
| `dietitian` | dietitian_id PK, name, email (unique), license_number |

### Reference data (loaded, never changed by users)
| Table | Columns |
|---|---|
| `food` | food_id PK, food_name, source_id (FDC id) |
| `food_nutrient` | (food_id, nutrient_name) PK, amount, unit |
| `catalogue_meal` | catalogue_meal_id PK, name, cuisine |
| `catalogue_meal_item` | catalogue_item_id PK, catalogue_meal_id FK, food_id FK, quantity |
| `evidence` | evidence_id PK, source_name, passage_ref |

Note from ERD-1: food–drug interactions are **not stored** in PostgreSQL; they are read from the knowledge graph at check time.

## MVP extensions (add them, and list them in the handoff so the team can update the ERD)
These columns/tables are needed to meet requirements already in the SRS; each one must be reported.
| Extension | Why |
|---|---|
| `twin_state.snapshot JSONB` and `twin_state.reason` | Reproduce the exact state a recommendation or simulation used (FR35, NFR11) |
| `meal.photo_key` (object storage key), `meal.client_request_id` (unique per user) | Photos in MinIO; idempotent saves (CI02, NFR05) |
| `meal.replaced_by`, `daily_record.replaced_by`, `medication.replaced_by` | History on correction (FR17) |
| `medication.product_set_id`, `medication.product_title` | Exact product confirmation (KG rule R6) |
| `food_nutrient` also: `is_missing` handled by absence; never insert zero for a missing value | FR10 |
| `catalogue_meal`: `curator`, `source`, `reviewed`, `kg_ingredients JSONB`, `tags` (cuisine, meal type, cost level) | Traceable catalogue; ranking by preference and budget (FR28) |
| `catalogue_meal_item.unit_grams` | Quantities in grams |
| `recommendation.request_id`, `recommendation.outdated_reason`, `recommendation.model_config JSONB` | FR30, FR39, NFR11 |
| `safety_check.detail JSONB`, `safety_check.rule_id` | Show the rule and evidence behind each check |
| `agent_result.payload JSONB`, `agent_result.state_version` | SI04 |
| `simulation_run` (run_id, user_id, state_id, kind, inputs JSONB, outputs JSONB, model_id, model_version, created_at) | FR19: model identity, inputs, horizon, uncertainty, reproducibility |
| `job` (job_id, kind, status, error, created_at, finished_at) | NFR14 job records |
| `audit_event` (actor, action, target, at) without personal content | Traceability without health data in logs (NFR08) |
| `idempotency_key` (key, user_id, endpoint, response_hash, created_at) | CI02 |

## Units
Mass in grams, energy in kcal (store kJ only if a source gives kJ, converting with 1 kcal = 4.184 kJ), height in cm,
weight in kg, durations in minutes, sleep as start/end timestamps (an overnight interval spans dates, FR14).
