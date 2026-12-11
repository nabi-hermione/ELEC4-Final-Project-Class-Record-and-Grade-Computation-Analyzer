# Class Record and Grade Computation Analyzer

A web system that imports class scores, computes weighted and transmuted grades automatically, and shows class statistics and grade reports.

**Live URL:** (ilagay dito ang Render link kapag na-deploy na)

### Problem statement
Instructors keep class records in spreadsheets where formulas break easily when rows or columns change, which leads to wrong grades. Students also cannot see how their final grade was computed.

### Objectives
- Import student scores from a CSV file and validate them.
- Let instructors set the grading criteria (component weights).
- Compute weighted grades, transmute them to the 1.00–5.00 scale, and mark each student Passed or Failed automatically.
- Show class statistics (average, highest, lowest, passing rate).
- Export a grade report that students and instructors can check.

### Intended users
- **Instructors:** upload scores, set grading criteria, view statistics and export grade reports.
- **Students:** view their own grades and how each grade was computed.

## 6. Processing pipeline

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

| # | Stage | File | Input | Output | Errors it catches |
|---|-------|------|-------|--------|-------------------|
| 1 | Acquire | `pipeline/acquire.py` | `data/raw/scores.csv` | list of row dictionaries (text) | `DataSourceError` if the file is missing or empty |
| 2 | Validate | `pipeline/validate.py` | rows from Acquire | rows with scores turned into numbers | `MissingFieldError`, `InvalidScoreError`; bad rows go to `rejected_rows.csv` |
| 3 | Clean | `pipeline/clean.py` | valid rows | trimmed names, uppercase IDs, no duplicate IDs (uses a set) | duplicate IDs are logged and dropped |
| 4 | Process | `pipeline/process.py`, `pipeline/grades.py` | clean rows | one result per student: midterm %, final term %, final %, grade, remark; plus class statistics | `InvalidWeightError` if weights do not total 100 |
| 6 | Store | `pipeline/store.py` | results | rows in `computed_grades`, one log row per stage in `pipeline_runs`, `data/processed/grade_report.csv`, `data/processed/last_run.json` | |

Run it: `python -m pipeline.run`

## 7. Course topics used in the code

| Topic | File | Function or class |
|-------|------|-------------------|
| Variables, data types, comments | `pipeline/grades.py` | `term_percentage`, `class_statistics` |
| input() | `pipeline/run.py` | `main` (`--interactive`) |
| Arithmetic operators + - * / | `pipeline/grades.py` | `term_percentage`, `final_percentage` |
| Floor division // and modulo % | `pipeline/grades.py`, `pipeline/run.py` | `round_half_up`, `format_run_time` |
| Exponent ** | `pipeline/grades.py` | `class_statistics` (standard deviation) |
| Strings and string methods | `pipeline/clean.py`, `pipeline/validate.py`, `pipeline/run.py` | `clean_name` (strip, split, capitalize), `CleanStage.run` (upper), `print_summary` (ljust, rjust) |
| if / elif / else | `pipeline/grades.py` | `remark` |
| for loop, continue | `pipeline/validate.py`, `pipeline/clean.py` | `ValidateStage.run`, `CleanStage.run` |
| while loop, break | `pipeline/grades.py` | `transmute` |
| Lists | `pipeline/validate.py` | quiz scores list in `validate_row` |
| Tuples | `pipeline/config.py` | `TRANSMUTATION_TABLE` |
| Dictionaries | `pipeline/config.py`, `pipeline/process.py` | weights, `StudentGrade.compute` result |
| Sets | `pipeline/clean.py` | `seen_ids` in `CleanStage.run` |
| Functions and modules | `pipeline/` package | one module per stage |
| Exceptions (custom) | `pipeline/exceptions.py` | `PipelineError`, `DataSourceError`, `MissingFieldError`, `InvalidScoreError`, `InvalidWeightError` |
| try / except / else / finally | `pipeline/acquire.py` | `AcquireStage.run` |
| File I/O | `pipeline/acquire.py`, `pipeline/store.py` | read CSV, `write_report`, `last_run.json` |
| Recursion | `pipeline/grades.py` | `recursive_sum` (base case: empty list) |
| Classes, objects, constructors, methods | `pipeline/process.py`, `pipeline/config.py` | `StudentGrade`, `GradingCriteria` |
| _protected and __private | `pipeline/base.py` | `self._errors`, `self.__started_at` |
| Inheritance and polymorphism | `pipeline/base.py` + every stage | `PipelineStage.run()` overridden by each stage |

Member 1 and Member 3 should add rows for the topics in their own files (models, API, pages).

## 13. Testing

Run all tests: `python -m unittest discover -s tests -v`

Save the output: `python -m unittest discover -s tests -v 2> docs/test-results.txt`

Pipeline tests:
- `tests/test_pipeline.py`: every stage with a good case, a bad case and an edge case; the overridden `run()` of each stage; the full pipeline run; `assertRaises` for `DataSourceError`, `MissingFieldError`, `InvalidScoreError`.
- `tests/test_grades.py`: every row of the transmutation table, the 74.5 boundary, Passed/Failed/INC, known scores giving a known grade, custom weights, recursion, class statistics, `assertRaises` for `InvalidWeightError`.

Sample data: `data/raw/scores.csv` has 30 rows (25 good fake students and 5 bad rows on purpose).

![Test results](docs/screenshots/test-results.png)

## 17. Contributors

| Name | GitHub username | Role |
|------|-----------------|------|
| Nathalie Kate L. Torio | [@k8trio](https://github.com/k8trio) | Backend: Flask app, database, REST API, deployment |
| Kate Diane G. Inoue | [@nabi-hermione](https://github.com/nabi-hermione) | Processing pipeline and grade computation |
| Raphael Russel T. Rico | [@russelraphael3-design](https://github.com/russelraphael3-design) | Frontend: pages, statistics, external API |