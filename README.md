# Class Record and Grade Computation Analyzer

A web system where instructors upload class scores, the system computes weighted and transmuted grades through a processing pipeline, and students sign in to see their own grade and how it was computed.

- **Live URL:** https://elec4-classrecordandgradecomputer.onrender.com
- **Architecture page:** `/architecture` on the live site, or open [docs/architecture.html](docs/architecture.html)
- **AI slop comparison page:** `/compare` on the live site

Instructors import scores, set grading criteria and review grades, class statistics and CSV or PDF reports. The system calculates Passed or Failed. Instructors can mark a record INC (Incomplete) while requirements are pending and send individual instructions by e-mail. The project is built with **Python and Flask**, stores records in **PostgreSQL** (SQLite when run locally), and is deployed on **Render**.

---
### Problem Statement

**Instructors** usually keep class records in spreadsheets. Formulas break when rows, columns or weights change, transmutation is done by hand, and mistakes are hard to spot.

**Students** often get only a final number and cannot see how their grade was computed.

This project gives instructors one place to import scores, compute grades with fixed rules and share the results, and gives each student a page that shows their own grade and the steps behind it.

### Objectives

- Import scores from a CSV file and reject bad rows with a clear reason (missing fields, scores outside 0 to 100, duplicate student IDs).
- Let the instructor set the component weights (class standing, exam, project) and the term weights (midterm, final term) for each class.
- Compute term grades, the final percentage and the transmuted grade (1.00 to 5.00). Allow instructors to mark a grade INC without losing scores.
- Show class statistics: average, highest, lowest, standard deviation, pass rate and grade distribution.
- Export the class grade report to CSV and to a PDF in the same look as the pages.
- E-mail passing grades and send individual requirements or next steps to students with INC or Failed remarks.

### Intended Users

| User | What they do |
|---|---|
| **Instructor** | Uploads scores, edits the class record, sets the grading criteria, views grades and statistics, exports CSV and PDF reports, e-mails grades, runs the pipeline |
| **Student** | Signs in with their student ID to view their own grade breakdown or an INC notice while the final grade is pending |

---

## Features

| # | Feature | Where |
|---|---|---|
| 1 | **CSV upload** with a three-step guide, downloadable template and expandable column examples above the file picker. The server computes grades, lists skipped rows with reasons and can save scores to a class. | CSV Upload page |
| 2 | **Class record** with editable scores and an Auto or INC selector for each student | Class Record page |
| 3 | **Grading criteria** per class (weights must add up to 100) and the transmutation table; changing the weights recomputes every grade in the class | Grading Criteria page |
| 4 | **Grade computation** with Passed, Failed and INC filters | Grades page, Dashboard |
| 5 | **Class statistics** and a **grade distribution chart** (QuickChart), with a "Chart unavailable" message when the API is down | Statistics page, Dashboard |
| 6 | **Grade report** download as CSV and as a PDF in the same theme | Dashboard, Grades page |
| 7 | **Grade notices** through Brevo. Send passing grades individually or in bulk. Preview a personalized notice for each INC or Failed student. | Class Record, Grades page |
| 8 | **Pipeline page** with the last run: each stage, records in and out, run time, rejected rows, and a Run button | Pipeline page (from the Dashboard) |
| 9 | **My grades** for students: their own grades only, with "How your grade was computed" | Student page |
| 10 | **Login and register** with clear error messages; each role only sees its own pages | All pages |
| 11 | **Client-side pagination** with Previous, Next, row range and page count. Choose 10 (default), 25 or 50 rows. | Class Record, Grades, Dashboard (Needs attention), CSV Upload (computed and skipped rows), Pipeline errors |

Every page shows a loading message, an error message and an empty message ("No students match."). Pages work on a phone, in light and dark mode, and with the keyboard.

### Grading Rules (default values)

| Part | Weight |
|---|---|
| Class standing (quizzes, averaged) | 30% |
| Exam | 40% |
| Project | 30% |
| Midterm / Final term | 50% / 50% |

| Final percentage | Grade |
|---|---|
| 97 to 100 | 1.00 |
| 94 to 96 | 1.25 |
| 91 to 93 | 1.50 |
| 88 to 90 | 1.75 |
| 85 to 87 | 2.00 |
| 82 to 84 | 2.25 |
| 79 to 81 | 2.50 |
| 76 to 78 | 2.75 |
| 75 | 3.00 (passing) |
| below 75 | 5.00 (failed) |

> **Note:** The weights are sample values. Each instructor sets their own on the Grading Criteria page; the final percentage is rounded half up before it is transmuted.

### Incomplete grades and class statistics

In **Class Record**, choose **INC** and click **Save** to keep a student's scores while their final grade is pending. A zero is a valid score. A missing required CSV value causes the row to be skipped. Neither automatically assigns INC.

When the student completes the work, update the scores, select **Auto** and save. The system recalculates Passed or Failed using the class criteria. Changing weights or reimporting scores preserves an existing INC designation.

- **My Grades** shows a pending notice for INC. CSV and PDF reports show INC and withhold the final percentage and numeric grade.
- **Dashboard and Statistics** count INC separately. Averages, rankings, grade distribution and pass rate use completed grades only. For example, 8 Passed, 2 Failed and 2 INC give a pass rate of 8 / 10 = 80%.
- **Grades** resets to the first page when the search or remark filter changes.

### Sending grade notices

1. Save a change to INC or Failed in **Class Record** to open the notification form. For an existing or imported record, open **Grades** and select **Notify** beside the student.
2. Enter one requirement or next step per line. Include a deadline and submission instructions when applicable. Closing the form discards the draft.
3. Select **Preview email**. Check the class, recipient and message. INC notices omit the numeric grade. Failed notices include it.
4. The assigned instructor selects **Send email** to submit the notice to Brevo. Saving a grade alone sends no e-mail. Preview works without Brevo credentials. Sending requires a valid student address and configured sender.

**Email passed grades** covers the entire selected class regardless of the current page or filter. It skips INC and Failed records and students without a valid e-mail address.

---

### Screenshots

| Login (desktop) | Login (phone) |
|:---:|:---:|
| <img src="docs/screenshots/login-desktop.png" width="640"> | <img src="docs/screenshots/login-phone.png" width="290"> |

| Dashboard (desktop) | Dashboard (phone) |
|:---:|:---:|
| <img src="docs/screenshots/dashboard-desktop.png" width="640"> | <img src="docs/screenshots/dashboard-phone.png" width="290"> |

| Class Record (desktop) | Class Record (phone) |
|:---:|:---:|
| <img src="docs/screenshots/class-record-desktop.png" width="640"> | <img src="docs/screenshots/class-record-phone.png" width="290"> |

| Grades (desktop) | Grades (phone) |
|:---:|:---:|
| <img src="docs/screenshots/grades-desktop.png" width="640"> | <img src="docs/screenshots/grades-phone.png" width="290"> |

| My Grades (desktop) | My Grades (phone) |
|:---:|:---:|
| <img src="docs/screenshots/my-grades-desktop.png" width="640"> | <img src="docs/screenshots/my-grades-phone.png" width="290"> |

| CSV Upload (desktop) | CSV Upload (phone) |
|:---:|:---:|
| <img src="docs/screenshots/upload-desktop.png" width="640"> | <img src="docs/screenshots/upload-phone.png" width="290"> |

| Pipeline (desktop) | Pipeline (phone) |
|:---:|:---:|
| <img src="docs/screenshots/pipeline-desktop.png" width="640"> | <img src="docs/screenshots/pipeline-phone.png" width="290"> |

| Architecture (desktop) | Architecture (phone) |
|:---:|:---:|
| <img src="docs/screenshots/architecture-desktop.png" width="640"> | <img src="docs/screenshots/architecture-phone.png" width="290"> |

| Statistics (desktop) |
|:---:|
| <img src="docs/screenshots/statistics-desktop.png" width="930"> |

---

## Tech Stack

| Technology | Purpose |
|---|---|
| Python 3.11+ (tested on 3.13) | Language and runtime |
| Flask 3.1 | Web server, pages and REST API |
| PostgreSQL (Render) · SQLite (local) | Database; `DATABASE_URL` picks PostgreSQL, otherwise `data/class_record.db` |
| HTML, CSS, JavaScript (no framework) | Jinja templates in `app/templates/`, one CSS and one JS file in `app/static/` |
| psycopg2-binary | PostgreSQL driver |
| requests | Calls to QuickChart and Brevo |
| reportlab, pillow | Makes the grade report PDF (`services/report_pdf.py`) |
| python-dotenv | Reads `.env` for local runs |
| Werkzeug | Password hashing |
| gunicorn | Production server on Render |
| unittest, unittest.mock | Built-in test tools |
| QuickChart, Brevo | External APIs (grade chart, grade notice e-mails) |
| Render (free tier) | Hosting |

Installed modules (`pip freeze`, same as `requirements.txt`): blinker 1.9.0, certifi 2026.11.20, charset-normalizer 3.5.3, click 8.5.1, Flask 3.1.2, gunicorn 23.0.0, idna 3.22, itsdangerous 2.2.0, Jinja2 3.1.6, MarkupSafe 3.0.4, packaging 26.4, pillow 13.0.0, psycopg2-binary 2.9.11, python-dotenv 1.2.4, reportlab 5.1.3, requests 2.34.2, urllib3 2.8.0, Werkzeug 3.1.9.

---

## Architecture

The full Architecture page, with a status legend (Live, Inactive, Simulated, Planned), every layer, the processing pipeline, two numbered flows and the deploy steps, is at **`/architecture`** and saved as [docs/architecture.html](docs/architecture.html).

```mermaid
flowchart TB
  U["Users<br/>Instructor · Student"] -->|"HTTPS · HTML, CSS, JS"| H["Hosting<br/>Render (live) · 127.0.0.1:8080"]
  H --> F["Frontend (app/templates, app/static)<br/>dashboard, grades, class record, upload, criteria,<br/>statistics, pipeline, my grades, login, register,<br/>architecture, compare"]
  F -->|"fetch · JSON · session cookie · CSRF token"| B["Backend<br/>server.py (pages, sign-in) → api.py (REST API) → pipeline/ · services/"]
  B -->|"SQL queries (database.py)"| D[("PostgreSQL / SQLite<br/>users · classes · grading_criteria · scores<br/>grades · computed_grades · pipeline_runs")]
  B -->|"HTTPS · JSON → PNG"| X["QuickChart<br/>grade distribution chart"]
  B -->|"HTTPS · JSON"| M["Brevo<br/>grade notice e-mails"]
```

| Layer | What is in it |
|---|---|
| Presentation | Jinja templates in `app/templates/` (shared `base.html` and `public_base.html`), `app/static/css/style.css`, `app/static/js/main.js` |
| Pages and sign-in | `server.py`: page routes, sessions, role checks, CSRF check, the student page, the CSV template download |
| API | `api.py`: Flask Blueprint under `/api` that returns JSON |
| Pipeline | `pipeline/`: Acquire, Validate, Clean, Process and Store stage classes, run in order by `pipeline/run.py` |
| Services | `services/charts.py` (QuickChart), `services/mailer.py` (Brevo), `services/report_pdf.py` (PDF report) |
| Data | Tables in `database.py`, sample data from `scripts/seed.py`, the scores CSV in `data/raw/`, reports and logs in `data/processed/` |

### Processing Pipeline

```mermaid
flowchart LR
  A["Acquire: read scores CSV<br/>(upload or data/raw/scores.csv)"] --> B["Validate: required fields,<br/>scores 0 to 100"]
  B -->|valid rows| C["Clean: trim names,<br/>remove duplicate IDs"]
  B -->|invalid rows| X["Error log<br/>rejected_rows.csv"]
  C --> D["Process: weighted grade,<br/>transmutation, Passed/Failed,<br/>class statistics"]
  D --> E[("Store: database<br/>computed_grades + pipeline_runs")]
  D --> R["Grade report<br/>grade_report.csv"]
  E --> F["REST API /api"]
  F --> G["Pages: grades, statistics, Pipeline page,<br/>QuickChart chart, CSV/PDF reports, e-mail"]
```

| # | Stage | File | Input | Output |
|---|---|---|---|---|
| 1 | Acquire | `pipeline/acquire.py` | a scores CSV | rows as dictionaries, each with its line number; `DataSourceError` if the file is missing or empty |
| 2 | Validate | `pipeline/validate.py` | rows from Acquire | rows with scores as numbers (quizzes split by `;`); bad rows go to `rejected_rows.csv` with `MissingFieldError` or `InvalidScoreError` |
| 3 | Clean | `pipeline/clean.py` | valid rows | trimmed names, uppercase IDs, duplicate IDs dropped (uses a set) |
| 4 | Process | `pipeline/process.py`, `pipeline/grades.py` | clean rows | midterm %, final term %, final %, grade and remark per student, plus class statistics |
| 5 | Model | none | | CS-01 is not a machine-learning project, so this stage is skipped |
| 6 | Store | `pipeline/store.py` | results | rows in `computed_grades`, one log row per stage in `pipeline_runs`, `grade_report.csv`, `last_run.json` |
| 7 | Serve and visualize | `api.py`, `app/templates/` | database rows | JSON from `/api`, the Pipeline and Statistics pages, CSV/PDF reports, e-mails |

Run it with `python -m pipeline.run`. The CSV Upload page and the Run button on the Pipeline page call the same `run_pipeline()`. The diagram is also in [docs/pipeline.md](docs/pipeline.md).

---

## Course Topics Used in the Code

| # | Topic | File | Function or where |
|---|---|---|---|
| 1 | Basic elements: variables, data types, comments, input, arithmetic operators (+ - * / // % **) | `pipeline/grades.py`, `pipeline/run.py` | `term_percentage()`, `final_percentage()`; `//` and `%` in `round_half_up()` and `format_run_time()`; `**` in `class_statistics()`; `input()` in `main()` with `--interactive` |
| 2 | Strings, numbers, string methods | `pipeline/clean.py`, `pipeline/validate.py`, `pipeline/run.py` | `clean_name()` (strip, split, capitalize); `upper()` in `CleanStage.run()`; `parse_score()`; `ljust`, `rjust` in `print_summary()` |
| 3 | Selection (if, if-else, if-elif-else) | `pipeline/grades.py`, `pipeline/validate.py` | `remark()`; required field checks in `validate_row()` |
| 4 | Loops (while, for, break, continue) | `pipeline/grades.py`, `pipeline/validate.py`, `pipeline/clean.py` | `while` and `break` in `transmute()`; `for` and `continue` in `ValidateStage.run()` and `CleanStage.run()` |
| 5 | Lists, tuples, dictionaries | `pipeline/config.py`, `pipeline/validate.py`, `pipeline/process.py`, `api.py` | `TRANSMUTATION_TABLE` (tuples); quiz score lists in `validate_row()`; weights and results as dictionaries; JSON responses |
| 6 | Functions, modules, sets | `pipeline/`, `services/`, `pipeline/clean.py`, `api.py` | one module per stage and per outside service; `seen_ids` set in `CleanStage.run()`; `_duplicate_rows()` |
| 7 | Exceptions (custom classes, try/except/else/finally) | `pipeline/exceptions.py`, `pipeline/acquire.py`, `services/charts.py`, `services/mailer.py`, `api.py` | `PipelineError`, `DataSourceError`, `MissingFieldError`, `InvalidScoreError`, `InvalidWeightError`, `ChartServiceError`, `MailError`; try/except/else/finally in `AcquireStage.run()`; `finally` removes the temp file in `upload_pipeline_run()` |
| 8 | File input/output | `pipeline/acquire.py`, `pipeline/store.py`, `pipeline/run.py` | read the CSV; write `grade_report.csv`, `rejected_rows.csv`, `last_run.json` |
| 9 | Recursion | `pipeline/grades.py` | `recursive_sum()` (base case: empty list) |
| 10 | Classes, objects, instance variables, methods, constructors | `pipeline/process.py`, `pipeline/config.py`, `pipeline/run.py` | `StudentGrade`, `GradingCriteria`, `Pipeline` |
| 11 | Access modifiers (_protected, __private) | `pipeline/base.py` | `self._errors`, `self.__started_at` |
| 12 | Inheritance and polymorphism | `pipeline/base.py`, every stage, `services/report_pdf.py` | `PipelineStage.run()` overridden by each stage; `GradeBars(Flowable)` overrides `draw()` |
| 13 | Git and GitHub | this repository | branches per member, pull requests, reviews |

---

## RESTful API Endpoints

All endpoints return JSON. Errors look like `{ "error": "Friendly message" }`. Every POST, PUT and DELETE needs the `X-CSRF-Token` header (the pages send it).

| Method | Endpoint | Description | Who can use it |
|---|---|---|---|
| GET · POST | `/api/users` | List users / create a user (`username`, `password`, `role`, `full_name`) | Instructor |
| GET · PUT · DELETE | `/api/users/<id>` | Read, edit (name, role, password, active, e-mail) or delete a user | Instructor |
| GET · POST | `/api/classes` | List classes / create a class (`code`, `name`, `instructor_id`) | Instructor |
| GET · PUT · DELETE | `/api/classes/<id>` | Read, edit or delete a class | Instructor |
| GET · POST | `/api/scores?class_id=` | List or add score rows (six scores, each 0 to 100) | Instructor |
| GET · PUT · DELETE | `/api/scores/<id>` | Read, edit or delete scores. PUT accepts `incomplete: true` for INC or `false` for Auto. Omitting the flag preserves the current mode. | Instructor |
| GET · POST | `/api/grading-criteria` | List or create criteria (`class_id`, `weights`, `term_weights`) | Instructor |
| GET · PUT · DELETE | `/api/grading-criteria/<id>` | Read, edit or delete criteria; weights must add up to 100; every grade in the class is recomputed | Instructor |
| GET | `/api/grades?class_id=` | Computed grades of a class | Instructor |
| GET | `/api/grades/my` | The signed-in student's grades | Student |
| GET | `/api/statistics/<class_id>` | Total enrollment in the grade list (`count`), completed grades (`graded`), `inc`, passed, failed and distribution. Summary metrics are null if all grades are pending. | Instructor |
| GET | `/api/charts/grade-distribution/<class_id>.png` | Grade chart image from QuickChart; `503` with a friendly error when it is down | Instructor |
| GET | `/api/pipeline/runs/latest` | Last pipeline run: each stage, records in and out, rejected rows | Instructor |
| POST | `/api/pipeline/runs` | Run the pipeline on `data/raw/scores.csv` | Instructor |
| POST | `/api/pipeline/upload` | Upload a CSV (`file`, optional `class_id`), run the pipeline and save the scores | Instructor |
| GET | `/api/reports/<class_id>.csv` · `/api/reports/<class_id>.pdf` | Grade report CSV download / PDF download | Instructor |
| GET | `/api/notifications/status` | Whether grade e-mails are set up | Instructor |
| POST | `/api/notifications/grades` | E-mail passing grades for `class_id`, optionally limited to `student_ids` | Instructor |
| POST | `/api/notifications/requirements` | Provide `class_id`, `student_id`, `remark` (INC or Failed), `requirements` (1–2,000 characters) and `action` (preview or send). Preview first, then send the same details in the same session. | Assigned instructor |

---

## External APIs and Payments

### External APIs

| API | Link | Purpose | Key needed | Status | Code |
|---|---|---|---|---|---|
| QuickChart | https://quickchart.io/documentation/ | Grade distribution chart on the Statistics page | No | Live | `services/charts.py` → `GET /api/charts/grade-distribution/<class_id>.png` |
| Brevo | https://developers.brevo.com/docs/send-a-transactional-email | Grade notice e-mail to students (free plan has a daily limit) | Yes (`BREVO_API_KEY`) | Live | `services/mailer.py` → `POST /api/notifications/grades` from the Grades page |

How each service is written: `requests` with a timeout (QuickChart 5 seconds, Brevo 10 seconds), a status code check, and a custom error (`ChartServiceError`, `MailError`), all inside `try...except`. Chart images are cached. The browser only calls our own `/api` routes, so the Brevo key never reaches the browser. When a service is down, the page shows a friendly message and the system keeps working.

> Brevo only sends from a sender address verified in Brevo (**Senders, domains & IPs**). Mail from a free address or an unauthenticated school domain may land in Spam.

### Requirements and e-mail previews

[Open the instructor’s requirements form](docs/screenshots/email-requirements.png). These examples use preview mode with Brevo sending disabled.

| INC notice | Failed notice |
|---|---|
| ![Requirements for an incomplete grade](docs/screenshots/email-preview.png) | ![Failed grade and consultation steps](docs/screenshots/email-failed-preview.png) |

### Received INC notice

This separate Gmail example shows the message delivered to a student, including the missing work, deadline and instructor contact.

![Received INC email with the final project, Laboratory Activity 5 and submission deadline](docs/screenshots/grade-email.png)

### Payments

- CS-01 does not collect money, so no payment provider is used.

---

## Installation and Running

Requires **Python 3.11 or newer** (`python --version`).

```bat
git clone https://github.com/nabi-hermione/ELEC4-Final-Project-Class-Record-and-Grade-Computation-Analyzer.git
cd ELEC4-Final-Project-Class-Record-and-Grade-Computation-Analyzer
python -m venv .venv
.venv\Scripts\activate.bat
pip install -r requirements.txt
copy .env.example .env
python -m unittest discover -s tests -v
python app.py
```

Then open http://127.0.0.1:8080 (always through the server, not by double-clicking an HTML file).

| Command | What it does |
|---|---|
| `python app.py` | Starts the server on http://127.0.0.1:8080 and seeds the database if it is empty |
| `flask --app app run --debug` | Starts Flask's debug server on http://127.0.0.1:5000 |
| `pip list` | Shows the installed modules |
| `python -m pipeline.run` | Runs the processing pipeline on `data/raw/scores.csv` |
| `python -m scripts.seed` | Adds any missing sample data |
| `python -m scripts.seed --reset` | Wipes the tables and adds fresh sample data |
| `python -m unittest discover -s tests -v` | Runs all tests |

> On Mac or Linux, use `source .venv/bin/activate` and `cp .env.example .env`. If Windows says "An attempt was made to access a socket in a way forbidden", change `PORT` in `.env` (for example `8090`).

---

## Environment Variables

| Variable | Description | Example |
|---|---|---|
| `SECRET_KEY` | Signs the session cookie; blank locally makes a new one each start | a long random text |
| `SESSION_COOKIE_SECURE` | `true` on Render (HTTPS only), `false` on your PC | `false` |
| `DATABASE_URL` | PostgreSQL URL; blank locally uses SQLite | Render's Internal Database URL |
| `DATABASE_PATH` | SQLite file (local) | `data/class_record.db` |
| `SEED_RESET` | `true` for one deploy wipes the tables and seeds again | `false` |
| `BREVO_API_KEY` | Brevo API key for grade e-mails (required to send, optional for preview) | from Brevo: SMTP & API → API keys |
| `MAIL_FROM_EMAIL` | Sender, verified in Brevo | `grades@example.com` |
| `MAIL_FROM_NAME` | Sender name students see | `Class Record` |
| `HOST`, `PORT` | Where `python app.py` listens (optional) | `127.0.0.1`, `8080` |

Real values go in `.env` only. It is listed in `.gitignore`, so it is never committed.

---

## Database and Sample Data

| Table | Columns |
|---|---|
| `users` | id, username (unique; student ID for students), password_hash, role (instructor / student), full_name, email, is_active, created_at |
| `classes` | id, code (unique), name, instructor_id → users, created_at |
| `grading_criteria` | id, class_id → classes, weights_json, term_weights_json, passing_percentage, max_score, updated_at |
| `scores` | id, class_id → classes, student_id → users, mid_quizzes, mid_exam, mid_project, final_quizzes, final_exam, final_project |
| `grades` | id, class_id → classes, student_id → users, midterm_percentage, final_term_percentage, final_percentage, grade, remark |
| `computed_grades` | student_id, last_name, first_name, section, midterm_percentage, final_term_percentage, final_percentage, grade, remark, run_id |
| `pipeline_runs` | id, run_id, stage, status, records_in, records_out, errors, run_time_ms, created_at |

Run the seed:

```bat
python -m scripts.seed
```

- 25 instructors and 25 students, with fake names and hashed passwords. Student names and scores come from the 25 clean rows of `data/raw/scores.csv`.
- 25 classes, 25 grading criteria, 25 score rows, 25 grades and 25 computed grades; `instructor01` teaches CPE412-4A and CPE412-4B.
- 20 pipeline run rows (4 runs × 5 stages).
- `data/raw/scores.csv` has 30 rows: 25 good ones and 5 bad ones on purpose (missing ID, scores of -5, 105 and "abc", one duplicate ID).
- The app seeds itself on every start and only adds what is missing. An older database without `users.email` gets the column added on start.

### Test Login Accounts

| Role | Username | Password |
|---|---|---|
| Instructor | `instructor01` (to `instructor25`) | `demo1234` |
| Student | `2022-0001`, `2022-0002`, `2022-0003` … (student ID) | `demo1234` |

---

## Testing

The integration tests use a temporary SQLite database and a separate reports folder. Run the suite from the project root with the virtual environment active.

```bat
python -m unittest discover -s tests -v
```

To save a new run in Windows Command Prompt, use the following command.

```bat
python -m unittest discover -s tests -v > docs\test-results.txt 2>&1
```

### Test results

**All 98 tests passed in 10.672 seconds.** [View the complete test log](docs/test-results.txt).

**Command and sample test output**

![Verbose test command and selected API, grading and email checks](docs/screenshots/test-run-start.png)

**Latest test result**

![Terminal showing 98 tests in 10.672 seconds with status OK](docs/screenshots/test-results.png)

### Test coverage

- `tests/test_pipeline.py`: every stage with a positive, negative and boundary case; each stage's overridden `run()` and the base class; the full pipeline run; `assertRaises` for `DataSourceError`, `MissingFieldError` and `InvalidScoreError`.
- `tests/test_grades.py`: every row of the transmutation table, the 74.5 boundary, Passed/Failed/INC, known scores giving a known grade, custom weights, recursion, class statistics, `assertRaises` for `InvalidWeightError`.
- `tests/test_api.py`: the API through the Flask test client: status codes and JSON, roles, bad input, duplicate users, criteria recomputing grades, CSV upload saving to a class, skipped and duplicate rows, CSV and PDF reports, seed counts.
- `tests/test_web_auth.py`: login, logout, roles, CSRF, students seeing only their own grade, public pages, the CSV template download.
- `tests/test_mail.py`: Brevo with `requests.post` **mocked**: sent, skipped, one student only, Brevo error, bad requests, saving an e-mail, HTML escaping.
- `tests/test_requirements.py`: seven tests for INC and Failed notices, matching previews to recipients, required input, instructor permissions, preview-only mode and changed remarks.
- `tests/test_services.py`: QuickChart with the request **mocked**: success, HTTP error, API failure, cache, bad data.
- `tests/test_ai_slop.py`: the same 10 rules against the AI slop version and the engineered version.

Only the built-in `unittest` and `unittest.mock` are used. No extra test packages.

---

## Deployment

- **Platform:** Render (free tier), Web Service from the `main` branch, plus a free Render PostgreSQL database
- **Build command:** `pip install -r requirements.txt` · **Start command:** `gunicorn app:app`
- **Environment:** every variable from `.env.example`, with `DATABASE_URL` set to the database's Internal URL and `SESSION_COOKIE_SECURE=true`.

### Free-Tier Limits We Hit

- The service sleeps after 15 minutes without visitors, so the first page load can take a while.
- The free PostgreSQL database expires 30 days after it is created, so it has to be made again (the app re-seeds an empty database on start).
- Brevo's free plan has a daily e-mail limit, and mail from an unauthenticated sender may land in Spam.

---

## AI Slop vs. Engineered Comparison

We asked an AI tool, with one short prompt each, for a dashboard and a CSV upload screen, and kept the output exactly as it came in `ai-slop/` (with desktop and phone screenshots). It is never deployed. The side-by-side screenshots are on the **Compare page** at `/compare`.

| Aspect | AI slop | Engineered |
|---|---|---|
| Code structure | One 450 to 480 line HTML file per screen; markup, CSS and JS mixed; no backend | Flask pages, REST API, pipeline stage classes and services in separate files |
| Readability | Long anonymous handlers, repeated markup, sample rows typed into the HTML | Small named functions and classes, one job each |
| Validation | Checks only the file extension and header names in the browser | Server checks file type and size, required fields and every score 0 to 100, with clear messages |
| Error handling | `alert()` pop-ups; nothing is sent, so no network errors | Loading / error / empty messages, one JSON error format, timeouts on outside APIs |
| Security | No sign-in; anyone opening the file sees all grades | Hashed passwords, roles, HttpOnly cookie, CSRF token, students see only their own grade |
| Accessibility | `alert()` pop-ups block the page; icon-only buttons | Labels on every field, skip link, focus outline, text with every colour |
| Responsiveness | Bootstrap grid; wide tables only scroll sideways on phones | Tables become stacked cards under 560px; checked on a 390px screen |
| Performance | Bootstrap, icons and Chart.js from a CDN | One small CSS and JS file; chart images cached |
| Tests | None | 98 automated tests |
| Documentation | A few inline comments | This README, Architecture page, comments |

**Same rules on both versions** (`tests/test_ai_slop.py`, saved in [docs/ai-slop-test-results.txt](docs/ai-slop-test-results.txt)): the slop version **fails 9 of 10** checks: scores outside 0 to 100 accepted, duplicate IDs kept, nothing saved through an API, dashboard numbers typed into the HTML, `alert()` for errors, a quoted comma in a name breaks the CSV, no server check of the file type, no sign-in, and Bootstrap, icons and Chart.js from a CDN. It passes one: user text is not put into `innerHTML`.

> **Note:** AI-generated code is only a starting point. It must be reviewed, tested and improved before use.

---

## AI Usage Disclosure

We used AI tools as assistants during development. The team made the design decisions, applied every change through our own branches and pull requests, ran and tested the system, and deployed it.

| Tool | What we used it for | What we did ourselves |
|---|---|---|
| ChatGPT (OpenAI) | Generated the comparison screens in `ai-slop/` and helped implement the CSV guide, pagination, INC remarks, personalized notices, tests and README updates | Selected the features, applied the changes on separate branches, tested the workflows and merged the changes |
| Claude (Anthropic) | Coding assistant: suggested and drafted code for the Flask pages and REST API, database and seed, pages and UI theme, CSV upload, external API services (QuickChart, Brevo), PDF and CSV reports, tests, and parts of this README; explained errors and Git steps | Chose the features, palette and flows; reviewed and applied the changes in our branches; ran the tests and tested every page on desktop and phone; set up Brevo, `.env` and Render; fixed issues we found while testing |

---

## Contributors

| Name | GitHub username | Role |
|---|---|---|
| Nathalie Kate L. Torio | [@k8trio](https://github.com/k8trio) | Backend: Flask app, database, REST API, deployment |
| Kate Diane G. Inoue | [@nabi-hermione](https://github.com/nabi-hermione) | Processing pipeline and grade computation |
| Raphael Russel T. Rico | [@russelraphael3-design](https://github.com/russelraphael3-design) | Frontend: pages, statistics, external APIs |
