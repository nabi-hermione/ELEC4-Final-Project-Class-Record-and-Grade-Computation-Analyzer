# CS-01 Processing Pipeline

The pipeline takes the instructors' scores CSV and turns it into final grades.
Run it from the project folder:

```
python -m pipeline.run
python -m pipeline.run --csv data/raw/other_scores.csv
python -m pipeline.run --interactive      # asks for the CSV path
```

Flask code can call it too: `from pipeline.run import run_pipeline` then `run_pipeline("path/to/upload.csv")`.

## Diagram

```mermaid
flowchart LR
  A["Acquire: read scores CSV<br/>data/raw/scores.csv"] --> B["Validate: required fields,<br/>scores 0 to 100"]
  B -->|valid rows| C["Clean: trim names,<br/>remove duplicate IDs"]
  B -->|invalid rows| X["Error log<br/>rejected_rows.csv"]
  C --> D["Process: weighted grade,<br/>transmutation, Passed/Failed,<br/>class statistics"]
  D --> E[("Store: SQLite<br/>computed_grades + pipeline_runs")]
  D --> R["Grade report<br/>grade_report.csv"]
  E --> F["REST API /api"]
  F --> G["Pages: grades, statistics,<br/>Pipeline page, QuickChart chart"]
```

Stage 5 (Model) is for machine-learning projects only, so CS-01 skips it. Stage 7 (Serve and visualize) is the Flask API and pages.

## What each stage takes in and gives out

| # | Stage | File | Input | Output | Errors it catches |
|---|-------|------|-------|--------|-------------------|
| 1 | Acquire | `pipeline/acquire.py` | `data/raw/scores.csv` | list of row dictionaries (text) | `DataSourceError` if the file is missing or empty |
| 2 | Validate | `pipeline/validate.py` | rows from Acquire | rows with scores turned into numbers | `MissingFieldError`, `InvalidScoreError`; bad rows go to `rejected_rows.csv` |
| 3 | Clean | `pipeline/clean.py` | valid rows | trimmed names, uppercase IDs, no duplicate IDs (uses a set) | duplicate IDs are logged and dropped |
| 4 | Process | `pipeline/process.py`, `pipeline/grades.py` | clean rows | one result per student: midterm %, final term %, final %, grade, remark; plus class statistics | `InvalidWeightError` if weights do not total 100 |
| 6 | Store | `pipeline/store.py` | results | rows in `computed_grades`, one log row per stage in `pipeline_runs`, `data/processed/grade_report.csv`, `data/processed/last_run.json` | |

Every stage logs records in, records out, errors and run time. The Pipeline page can read the last run from `data/processed/last_run.json` or from the `pipeline_runs` table.

## Grade formula

Settings come from `config/grading_criteria.json`, so the instructor can change them without editing code.

1. Class standing = average of the quiz scores for the term.
2. Term % = class standing × 30% + exam × 40% + project × 30% (default weights).
3. Final % = midterm % × 50% + final term % × 50%.
4. Final % is rounded half up to a whole number, then transmuted:

| Percentage | Grade |
|-----------|-------|
| 97–100 | 1.00 |
| 94–96 | 1.25 |
| 91–93 | 1.50 |
| 88–90 | 1.75 |
| 85–87 | 2.00 |
| 82–84 | 2.25 |
| 79–81 | 2.50 |
| 76–78 | 2.75 |
| 75 | 3.00 |
| Below 75 | 5.00 |

5. Grade 3.00 or better = Passed. 5.00 = Failed.

## Input CSV format

| Column | Meaning | Example |
|--------|---------|---------|
| student_id | Student number | 2022-0001 |
| last_name, first_name | Fake student name | Dela Cruz, Juan |
| section | Class section | BSCPE-4A |
| mid_quizzes | Midterm quiz scores (0–100), split by `;` | 85;90;78 |
| mid_exam | Midterm exam score (0–100) | 88 |
| mid_project | Midterm project or lab score (0–100) | 90 |
| fin_quizzes, fin_exam, fin_project | Same, for the final term | 80;84;90 |

The sample file has 25 good students and 5 bad rows on purpose (blank ID, negative score, score over 100, a letter instead of a number, and a duplicate ID) to show validation and cleaning.