# Class Record and Grade Computation Analyzer

A web system that imports class scores, computes weighted and transmuted grades automatically, and shows class statistics and grade reports.

**Live URL:** (ilagay dito ang Render link kapag na-deploy na)

---

## 1. Project Overview

The **Class Record and Grade Computation Analyzer** aims to simplify the management of student academic records. It processes student scores, calculates weighted and transmuted grades, determines passing remarks, and generates grade reports.

The project combines **Python programming concepts** with a planned web-based interface to make grade information easier to manage and understand.

---

## 2. Problem Statement

**Instructors** commonly manage class records using spreadsheets. However, spreadsheet formulas may become inaccurate when rows, columns, or grading criteria are changed. Manual computations can also take time and may result in errors.

**Students** may also have difficulty understanding how their final grades are calculated.

This project addresses these concerns by providing an organized process for validating scores, computing grades, and presenting academic results.

---

## 3. Project Objectives

The project aims to:

- Import student scores from CSV files and validate the submitted records.
- Apply configurable grading criteria and component weights.
- Calculate weighted and transmuted grades using the prescribed grading scale.
- Automatically determine whether students passed or failed.
- Present class statistics such as average, highest grade, lowest grade, and passing rate.
- Generate grade reports for reviewing student performance.

---

## 4. Intended Users

### Instructors

- Manage student grade records.
- Provide student score data.
- Review computed grades and class statistics.
- Access generated grade reports.

### Students

- Review their academic performance.
- Understand how their grades are computed.
- Check their individual grade records when the student-facing features become available.

---

## 5. Scope and Features

The project focuses on processing student scores and presenting the resulting academic information.

### Main Features

- **CSV Score Processing** – Reads student scores from CSV files.
- **Data Validation** – Checks required fields and score values.
- **Grade Computation** – Calculates weighted and transmuted grades.
- **Class Statistics** – Provides a summary of class performance.
- **Grade Records** – Presents student grade information.
- **Processing Pipeline** – Organizes the stages involved in processing student records.
- **System Architecture** – Documents how the frontend, application, processing, and data layers are intended to work together.

> **Note:** Some web application integrations and visualizations are still under development.

---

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

## 8. REST API

The API uses JSON and consistent `{ "error": "message" }` error responses.
Instructor endpoints require an instructor session. Student grade endpoints require a
student session. Mutating API requests require the `X-CSRF-Token` header.

| Method | Path | Description | Request body | Role |
|---|---|---|---|---|
| GET | `/api/users` | List users | None | Instructor |
| POST | `/api/users` | Create a user | `username`, `password`, `role`, `full_name` | Instructor |
| GET/PUT/DELETE | `/api/users/<id>` | Read, edit, or delete a user | PUT fields | Instructor |
| GET/POST | `/api/classes` | List or create classes | `code`, `name`, `instructor_id` | Instructor |
| GET/PUT/DELETE | `/api/classes/<id>` | Read, edit, or delete a class | PUT fields | Instructor |
| GET/POST | `/api/scores` | List or create score rows | Score component fields | Instructor |
| GET/PUT/DELETE | `/api/scores/<id>` | Read, edit, or delete a score row | PUT fields | Instructor |
| GET/POST | `/api/grading-criteria` | List or create criteria | `class_id`, `weights`, `term_weights` | Instructor |
| GET/PUT/DELETE | `/api/grading-criteria/<id>` | Read, edit, or delete criteria | PUT fields | Instructor |
| GET | `/api/grades` | List class grades | None | Instructor |
| GET | `/api/grades/my` | List the signed-in student's grades | None | Student |
| GET | `/api/statistics/<class_id>` | Class statistics | None | Instructor |
| GET | `/api/reports/<class_id>.csv` | Download a CSV report | None | Instructor |
| GET | `/api/notifications/status` | Whether grade e-mails can be sent | None | Instructor |
| POST | `/api/notifications/grades` | E-mail students their grade through Brevo | `class_id`, optional `student_ids` | Instructor |

## 9. Frontend Pages

The frontend provides the interface for viewing and understanding the information produced by the grade computation system.

The current frontend templates include:

| **Page** | **Description** |
|---|---|
| Dashboard | Displays summary cards and an overview of class performance. |
| Grade Records | Presents the student grade list. |
| Statistics | Provides an interface for viewing class statistics and grade distribution. |
| Processing Pipeline | Shows the stages involved in processing student records. |
| System Architecture | Presents the conceptual architecture and technology stack. |
| AI Slop Comparison | Compares AI-generated interface examples with structured and improved code. |

The frontend uses **HTML templates, CSS, and JavaScript**. Some displayed values and visualizations remain placeholders while backend integration is in progress.

### Sign-in and Role Access

Every account is a row in the `users` table with its own hashed password. Students sign in with their student ID
(for example `2022-0001`); instructors sign in with their username (for example `instructor01`). Students see only
their own grades. The Architecture page (`/architecture`) and the AI slop comparison (`/compare`) are public and
linked from the sign-in page.

Set `SECRET_KEY` to a long, random value before deployment. Set `SESSION_COOKIE_SECURE=true` when serving the site over HTTPS. For local development, the app generates an ephemeral session key if `SECRET_KEY` is not set.

---

## 10. System Architecture

The system follows a **layered architecture** that separates the user interface, application logic, grade processing, and data storage.

### Architecture Layers

1. **Presentation Layer** – Contains the HTML templates, CSS, and JavaScript used to display the system interface.
2. **Application Layer** – Intended to handle application routes, user requests, and communication between the frontend and backend.
3. **Processing Layer** – Contains the Python pipeline responsible for acquiring, validating, cleaning, processing, and storing student grade records.
4. **Data Layer** – Intended to store processed grade records and pipeline history.
5. **Reports and Visualization Layer** – Intended to present grade reports, class statistics, and charts.

### Technology Stack

| **Technology** | **Purpose** | **Status** |
|---|---|---|
| Python | Grade computation and processing pipeline | Existing |
| Flask | Web application framework | In Progress |
| SQLite | Database storage | In Progress |
| HTML and CSS | Frontend structure and styling | In Progress |
| JavaScript | Frontend interactions | In Progress |
| QuickChart | Grade distribution visualization | Planned |
| Brevo | Grade notice e-mails to students | Built (needs API key) |

---

## 11. External API and Visualization

The project plans to use **QuickChart** to generate visual representations of student grade data.

### Planned Visualizations

- **Grade Distribution Chart** – Shows the distribution of student grades.
- **Class Performance Overview** – Presents an overview of the class's academic performance.
- **Passing and Failing Distribution** – Illustrates the distribution of students who passed and failed.

These visualizations are intended to help instructors understand and evaluate the overall performance of their classes.

### Implementation Status

> **Note:** QuickChart integration is currently planned. The dashboard and statistics templates contain placeholders while the required grade data and API integration are being prepared.

### Grade e-mails (Brevo)

On the **Grades** page the instructor types each student's e-mail (or adds an `email`
column to the CSV upload), then clicks **Email grades**. Every student with an e-mail gets
a grade notice in the app's colours; students with no e-mail are skipped. The small mail
button on a row sends to that student only. The code is in `services/mailer.py` and calls
Brevo's transactional e-mail API (`POST https://api.brevo.com/v3/smtp/email`) with a
10 second timeout. Tests in `tests/test_mail.py` replace the HTTP call, so they never send mail.

Setup:

1. Make a free account at brevo.com.
2. **Senders, domains & IPs** -> **Senders** -> add and verify the e-mail you will send from.
3. **SMTP & API** -> **API keys** -> generate a key.
4. Locally: put `BREVO_API_KEY`, `MAIL_FROM_EMAIL` (the verified sender) and `MAIL_FROM_NAME`
   in your `.env` file (see below). On Render: add the same names in the web service's **Environment** tab.

Without the key and sender, the **Email grades** button is switched off and the
Architecture page shows Brevo as Inactive.

### Settings file (.env)

The app reads a `.env` file in the project folder when it starts (`python-dotenv`, loaded in `database.py`).
Values already set in the environment, such as Render's, are not replaced. `.env` is in `.gitignore`.

```bat
copy .env.example .env
notepad .env
python app.py
```

Keep `SESSION_COOKIE_SECURE=false` and `DATABASE_URL` blank in your local `.env`; Render uses `true`
and its own database URL.

## 12. Database setup and sample data

The app uses PostgreSQL when `DATABASE_URL` is set. For local development it uses
`data/class_record.db` through SQLite.

### Render PostgreSQL

1. In Render, create a PostgreSQL database.
2. Open the database's **Connect** page and copy the **Internal Database URL**.
3. In the Render web service, add `DATABASE_URL` with that internal URL.
4. Add `SECRET_KEY` and `SESSION_COOKIE_SECURE=true`.
5. Redeploy the web service. The app creates the tables and seeds fake records
   automatically when the database is empty.

To inspect the live database, open the PostgreSQL database in Render and use
**Connect** -> **PSQL Command**, or use the External Database URL in pgAdmin,
DBeaver, or another PostgreSQL client.

Local seed command:

```bat
python -m scripts.seed
```

The seed creates 25 fake instructors, 25 fake students (names and scores from the 25 clean rows of
`data/raw/scores.csv`), 25 classes, 25 grading criteria rows, 25 score rows, 25 grade rows, 25 computed grades
and 20 pipeline run rows (4 runs × 5 stages). It runs on every start and only adds what is missing.
`python -m scripts.seed --reset` (or `SEED_RESET=true` on Render for one deploy) wipes the tables and seeds again.

| Role | Username | Password |
|---|---|---|
| Instructor | `instructor01` to `instructor25` | `demo1234` |
| Student | `2022-0001`, `2022-0003`, … (student ID) | `demo1234` |

## 13. Testing

Run all tests: `python -m unittest discover -s tests -v`

Save the output: `python -m unittest discover -s tests -v 2> docs/test-results.txt`

Pipeline tests:
- `tests/test_pipeline.py`: every stage with a good case, a bad case and an edge case; the overridden `run()` of each stage; the full pipeline run; `assertRaises` for `DataSourceError`, `MissingFieldError`, `InvalidScoreError`.
- `tests/test_grades.py`: every row of the transmutation table, the 74.5 boundary, Passed/Failed/INC, known scores giving a known grade, custom weights, recursion, class statistics, `assertRaises` for `InvalidWeightError`.

Sample data: `data/raw/scores.csv` has 30 rows (25 good fake students and 5 bad rows on purpose).

![Test results](docs/screenshots/test-results.png)

## 14. Deployment

The Render web service uses:

- Build command: `pip install -r requirements.txt`
- Start command: `gunicorn app:app`
- Environment variable: `DATABASE_URL` from the Render PostgreSQL database
- Environment variables: `SECRET_KEY`, `SESSION_COOKIE_SECURE=true`
- For grade e-mails: `BREVO_API_KEY`, `MAIL_FROM_EMAIL`, `MAIL_FROM_NAME`

The app creates its schema and seed records at startup. Render PostgreSQL is
persistent, so the database does not disappear when the web service restarts.
The live URL must be placed in the README, repository About box, and presentation
sign-up sheet.

## 15. AI Slop Comparison

The project includes an **AI Slop Comparison** activity that evaluates quickly generated frontend examples against the improved project implementation.

### AI-Generated Interface Examples

Two original interface examples were created:

- **Dashboard Interface** – Displays summary cards, a student grades table, and grade distribution charts.
- **CSV Score Upload Interface** – Includes a CSV file input, upload controls, format instructions, and a preview table.

The original examples are preserved in the `ai-slop/` directory, together with their desktop and mobile screenshots.

### Code Quality Comparison

The comparison evaluates ten software quality criteria:

1. Code structure
2. Readability
3. Input validation
4. Error handling
5. Security
6. Accessibility
7. Responsiveness
8. Performance
9. Testing
10. Documentation

The comparison identifies actual implementation differences, including the improved CSV parser, file-size checks, required-field validation, score-range validation, visible error messages, and limited preview rows.

### Testing Evidence

The project includes automated tests for:

- Grade computation and statistics (`tests/test_grades.py`)
- Data processing pipeline (`tests/test_pipeline.py`)
- External chart service (`tests/test_services.py`)

The project test suite completed with **67 tests passed**. These tests cover project logic, services, authentication, and database API behavior.

### Screenshots

Original AI Slop screenshots are preserved in `ai-slop/screenshots/` and copied to `app/static/images/ai-slop/` for display on the AI Slop Comparison page.

### Important Notes

- The original AI Slop examples are for comparison and are not part of the deployed application.
- The improved CSV upload page currently performs demonstration validation only. It does not save records to the database.
- AI-generated code should be reviewed, tested, and improved before being used in an actual application.

## 16. Project Directory Structure

The repository is organized into folders for the frontend, processing pipeline, configuration, data, documentation, and tests.

| Directory or File | Description |
|---|---|
| `app/templates/` | HTML templates for the frontend pages. |
| `app/static/css/` | Stylesheets for the user interface. |
| `app/static/js/` | JavaScript files for frontend interactions. |
| `ai-slop/` | AI-generated dashboard and CSV upload examples with screenshots. |
| `config/` | Grading criteria configuration. |
| `data/raw/` | Source CSV files containing student scores. |
| `data/processed/` | Directory for processed output files. |
| `docs/` | Project documentation and test results. |
| `pipeline/` | Python modules for the grade processing pipeline. |
| `tests/` | Automated tests for the pipeline and grade computation. |
| `README.md` | Main project documentation.

## 17. Contributors

| Name | GitHub username | Role |
|------|-----------------|------|
| Nathalie Kate L. Torio | [@k8trio](https://github.com/k8trio) | Backend: Flask app, database, REST API, deployment |
| Kate Diane G. Inoue | [@nabi-hermione](https://github.com/nabi-hermione) | Processing pipeline and grade computation |
| Raphael Russel T. Rico | [@russelraphael3-design](https://github.com/russelraphael3-design) | Frontend: pages, statistics, external API |