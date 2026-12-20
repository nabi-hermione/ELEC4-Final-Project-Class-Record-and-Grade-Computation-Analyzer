"""Tests for every pipeline stage: a good case, a bad case and an edge case each."""
import csv
import json
import os
import shutil
import sqlite3
import tempfile
import unittest
from contextlib import closing

from pipeline.acquire import AcquireStage
from pipeline.base import PipelineStage
from pipeline.clean import CleanStage, clean_name
from pipeline.config import GradingCriteria
from pipeline.exceptions import (DataSourceError, InvalidScoreError, MissingFieldError,
                                 PipelineError)
from pipeline.process import ProcessStage, StudentGrade
from pipeline.run import Pipeline, run_pipeline
from pipeline.store import StoreStage
from pipeline.validate import ValidateStage, parse_score, validate_row

HEADER = ["student_id", "last_name", "first_name", "section", "mid_quizzes", "mid_exam",
          "mid_project", "fin_quizzes", "fin_exam", "fin_project"]


def raw_row(**changes):
    """A good raw row (all text, like it comes from the CSV). Change fields with keywords."""
    row = {"student_id": "2022-0001", "last_name": "Dela Cruz", "first_name": "Juan",
           "section": "BSCPE-4A", "mid_quizzes": "80;80;80", "mid_exam": "90",
           "mid_project": "70", "fin_quizzes": "90;90;90", "fin_exam": "90",
           "fin_project": "85", "_row": 2}
    row.update(changes)
    return row


def write_csv(path, rows):
    with open(path, "w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=HEADER)
        writer.writeheader()
        for row in rows:
            writer.writerow({key: row[key] for key in HEADER})


class TempFolderTestCase(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.csv_path = os.path.join(self.folder, "scores.csv")
        self.db_path = os.path.join(self.folder, "test.db")
        self.output_dir = os.path.join(self.folder, "processed")

    def tearDown(self):
        shutil.rmtree(self.folder, ignore_errors=True)


# ---------- Base class and polymorphism ----------

class TestPipelineStageBase(unittest.TestCase):
    def test_base_run_must_be_overridden(self):
        with self.assertRaises(NotImplementedError):
            PipelineStage().run([])

    def test_every_stage_is_a_pipeline_stage(self):
        stages = [AcquireStage(), ValidateStage(), CleanStage(), ProcessStage(GradingCriteria()), StoreStage()]
        for stage in stages:
            with self.subTest(stage=stage.name):
                self.assertIsInstance(stage, PipelineStage)
                # each child class has its OWN run(), not the parent's
                self.assertIsNot(type(stage).run, PipelineStage.run)

    def test_execute_logs_records_in_and_out(self):
        stage = CleanStage()
        stage.execute([raw_row(), raw_row()])  # second one is a duplicate
        self.assertEqual(stage.log["stage"], "Clean")
        self.assertEqual(stage.log["status"], "done")
        self.assertEqual(stage.log["records_in"], 2)
        self.assertEqual(stage.log["records_out"], 1)
        self.assertEqual(stage.log["errors"], 1)

    def test_execute_marks_failed_stage(self):
        stage = AcquireStage("missing.csv")
        with self.assertRaises(DataSourceError):
            stage.execute([])
        self.assertEqual(stage.log["status"], "failed")


# ---------- Stage 1: Acquire ----------

class TestAcquireStage(TempFolderTestCase):
    def test_reads_all_rows(self):
        write_csv(self.csv_path, [raw_row(), raw_row(student_id="2022-0002")])
        rows = AcquireStage(self.csv_path).run()
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[1]["student_id"], "2022-0002")
        self.assertEqual(rows[0]["_row"], 2)   # line number kept for error messages

    def test_missing_file_raises_data_source_error(self):
        with self.assertRaises(DataSourceError):
            AcquireStage(os.path.join(self.folder, "nope.csv")).run()

    def test_header_only_file_raises_data_source_error(self):
        write_csv(self.csv_path, [])
        with self.assertRaises(DataSourceError):
            AcquireStage(self.csv_path).run()

    def test_sample_csv_has_at_least_20_rows(self):
        rows = AcquireStage(os.path.join("data", "raw", "scores.csv")).run()
        self.assertGreaterEqual(len(rows), 20)


# ---------- Stage 2: Validate ----------

class TestValidateStage(unittest.TestCase):
    def test_good_row_passes_and_scores_become_numbers(self):
        result = ValidateStage().run([raw_row()])
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["mid_quizzes"], [80.0, 80.0, 80.0])
        self.assertEqual(result[0]["mid_exam"], 90.0)

    def test_bad_rows_are_rejected_with_reason(self):
        rows = [raw_row(), raw_row(student_id=""), raw_row(mid_exam="-1"), raw_row(fin_exam="abc")]
        stage = ValidateStage()
        result = stage.run(rows)
        self.assertEqual(len(result), 1)
        self.assertEqual(len(stage.rejected), 3)
        self.assertEqual(len(stage.errors), 3)

    def test_boundary_scores(self):
        self.assertEqual(parse_score("mid_exam", "0"), 0.0)       # lowest allowed
        self.assertEqual(parse_score("mid_exam", "100"), 100.0)   # highest allowed
        with self.assertRaises(InvalidScoreError):
            parse_score("mid_exam", "100.01")                     # just over max

    def test_raises_on_wrong_input_type(self):
        with self.assertRaises(TypeError):
            ValidateStage().run("not a list")

    def test_missing_field_error(self):
        with self.assertRaises(MissingFieldError):
            validate_row(raw_row(last_name="   "))

    def test_blank_score_is_missing_field(self):
        with self.assertRaises(MissingFieldError):
            validate_row(raw_row(fin_project=""))

    def test_invalid_score_error(self):
        with self.assertRaises(InvalidScoreError):
            validate_row(raw_row(mid_quizzes="80;101;90"))

    def test_custom_errors_are_pipeline_errors(self):
        self.assertTrue(issubclass(InvalidScoreError, PipelineError))
        self.assertTrue(issubclass(MissingFieldError, PipelineError))


# ---------- Stage 3: Clean ----------

class TestCleanStage(unittest.TestCase):
    def test_trims_and_fixes_capitals(self):
        result = CleanStage().run([raw_row(last_name="  dela CRUZ ", first_name="juan",
                                           student_id=" 2022-0001 ", section=" bscpe-4a ")])
        self.assertEqual(result[0]["last_name"], "Dela Cruz")
        self.assertEqual(result[0]["first_name"], "Juan")
        self.assertEqual(result[0]["student_id"], "2022-0001")
        self.assertEqual(result[0]["section"], "BSCPE-4A")

    def test_removes_duplicate_ids_keeps_first(self):
        rows = [raw_row(first_name="First"), raw_row(first_name="Second"), raw_row(student_id="2022-0002")]
        result = CleanStage().run(rows)
        self.assertEqual(len(result), 2)
        self.assertEqual(result[0]["first_name"], "First")

    def test_empty_list_gives_empty_list(self):
        self.assertEqual(CleanStage().run([]), [])

    def test_raises_on_wrong_input_type(self):
        with self.assertRaises(TypeError):
            CleanStage().run(None)

    def test_clean_name_extra_spaces(self):
        self.assertEqual(clean_name("  maria   clara "), "Maria Clara")


# ---------- Stage 4: Process ----------

class TestProcessStage(unittest.TestCase):
    def setUp(self):
        self.criteria = GradingCriteria()

    def valid(self, **changes):
        return validate_row(raw_row(**changes))

    def test_computes_grade_and_remark(self):
        # midterm: 80*.3 + 90*.4 + 70*.3 = 81 ; final term: 90*.3 + 90*.4 + 85*.3 = 88.5
        # final: (81 + 88.5) / 2 = 84.75 -> rounds to 85 -> 2.00
        result = ProcessStage(self.criteria).run([self.valid()])[0]
        self.assertAlmostEqual(result["midterm_percentage"], 81.0)
        self.assertAlmostEqual(result["final_term_percentage"], 88.5)
        self.assertAlmostEqual(result["final_percentage"], 84.75)
        self.assertEqual(result["grade"], 2.00)
        self.assertEqual(result["remark"], "Passed")

    def test_low_scores_fail(self):
        row = self.valid(mid_quizzes="60;60", mid_exam="60", mid_project="60",
                         fin_quizzes="60", fin_exam="60", fin_project="60")
        result = ProcessStage(self.criteria).run([row])[0]
        self.assertEqual(result["grade"], 5.00)
        self.assertEqual(result["remark"], "Failed")

    def test_exactly_75_passes(self):
        row = self.valid(mid_quizzes="75", mid_exam="75", mid_project="75",
                         fin_quizzes="75", fin_exam="75", fin_project="75")
        result = ProcessStage(self.criteria).run([row])[0]
        self.assertEqual(result["grade"], 3.00)
        self.assertEqual(result["remark"], "Passed")

    def test_statistics_are_computed(self):
        stage = ProcessStage(self.criteria)
        stage.run([self.valid(), self.valid(student_id="2022-0002")])
        self.assertEqual(stage.statistics["count"], 2)
        self.assertEqual(stage.statistics["pass_rate"], 100.0)

    def test_raises_on_wrong_input_type(self):
        with self.assertRaises(TypeError):
            ProcessStage(self.criteria).run("bad")

    def test_student_grade_term_method(self):
        student = StudentGrade(self.valid(), self.criteria)
        self.assertAlmostEqual(student.term("mid"), 81.0)


# ---------- Stage 6: Store ----------

class TestStoreStage(TempFolderTestCase):
    def results(self):
        criteria = GradingCriteria()
        return ProcessStage(criteria).run([validate_row(raw_row()),
                                           validate_row(raw_row(student_id="2022-0002"))])

    def test_saves_grades_and_report(self):
        StoreStage(self.db_path, self.output_dir).run(self.results())
        with closing(sqlite3.connect(self.db_path)) as connection:
            count = connection.execute("SELECT COUNT(*) FROM computed_grades").fetchone()[0]
        self.assertEqual(count, 2)
        with open(os.path.join(self.output_dir, "grade_report.csv"), encoding="utf-8") as file:
            lines = list(csv.DictReader(file))
        self.assertEqual(len(lines), 2)
        self.assertEqual(lines[0]["grade"], "2.00")

    def test_running_twice_does_not_duplicate(self):
        StoreStage(self.db_path, self.output_dir).run(self.results())
        StoreStage(self.db_path, self.output_dir).run(self.results())
        with closing(sqlite3.connect(self.db_path)) as connection:
            count = connection.execute("SELECT COUNT(*) FROM computed_grades").fetchone()[0]
        self.assertEqual(count, 2)

    def test_empty_results_still_writes_header_only_report(self):
        StoreStage(self.db_path, self.output_dir).run([])
        with open(os.path.join(self.output_dir, "grade_report.csv"), encoding="utf-8") as file:
            self.assertEqual(len(file.readlines()), 1)

    def test_raises_on_wrong_input_type(self):
        with self.assertRaises(TypeError):
            StoreStage(self.db_path, self.output_dir).run(None)


# ---------- Whole pipeline (run.py) ----------

class TestRunPipeline(TempFolderTestCase):
    def test_full_run_logs_every_stage(self):
        write_csv(self.csv_path, [raw_row(), raw_row(student_id=""), raw_row(),
                                  raw_row(student_id="2022-0002")])
        summary = run_pipeline(self.csv_path, self.db_path, self.output_dir, GradingCriteria())
        names = [log["stage"] for log in summary["stages"]]
        self.assertEqual(names, ["Acquire", "Validate", "Clean", "Process", "Store"])
        counts = [(log["records_in"], log["records_out"]) for log in summary["stages"]]
        self.assertEqual(counts, [(0, 4), (4, 3), (3, 2), (2, 2), (2, 2)])
        self.assertEqual(len(summary["rejected_rows"]), 1)
        with closing(sqlite3.connect(self.db_path)) as connection:
            logged = connection.execute("SELECT COUNT(*) FROM pipeline_runs").fetchone()[0]
        self.assertEqual(logged, 5)
        with open(os.path.join(self.output_dir, "last_run.json"), encoding="utf-8") as file:
            self.assertEqual(json.load(file)["run_id"], 1)

    def test_missing_csv_fails_and_marks_stages(self):
        pipeline = Pipeline(os.path.join(self.folder, "nope.csv"), self.db_path, self.output_dir, GradingCriteria())
        with self.assertRaises(DataSourceError):
            pipeline.run()
        with open(os.path.join(self.output_dir, "last_run.json"), encoding="utf-8") as file:
            stages = json.load(file)["stages"]
        self.assertEqual(stages[0]["status"], "failed")
        self.assertEqual(stages[1]["status"], "skipped")

if __name__ == "__main__":
    unittest.main()