"""Run the whole pipeline in order:  python -m pipeline.run

Options:
  --csv PATH        scores file to read (default: data/raw/scores.csv)
  --interactive     ask for the CSV path with input()
"""
import argparse
import csv
import json
import os
import sys

from pipeline.acquire import DEFAULT_CSV_PATH, AcquireStage
from pipeline.clean import CleanStage
from pipeline.config import GradingCriteria
from pipeline.exceptions import PipelineError
from pipeline.process import ProcessStage
from pipeline.store import DEFAULT_DB_PATH, DEFAULT_OUTPUT_DIR, StoreStage
from pipeline.validate import ValidateStage


class Pipeline:
    """Holds the stages and runs them one after another."""

    def __init__(self, csv_path=DEFAULT_CSV_PATH, db_path=DEFAULT_DB_PATH,
                 output_dir=DEFAULT_OUTPUT_DIR, criteria=None):
        self.criteria = criteria or GradingCriteria.load()
        self.acquire = AcquireStage(csv_path)
        self.validate = ValidateStage(self.criteria.max_score)
        self.clean = CleanStage()
        self.process = ProcessStage(self.criteria)
        self.store = StoreStage(db_path, output_dir)
        self.stages = [self.acquire, self.validate, self.clean, self.process, self.store]
        self.output_dir = output_dir

    def run(self):
        records = []
        logs = []
        for stage in self.stages:
            try:
                records = stage.execute(records)   # same call for every stage (polymorphism)
            except PipelineError:
                logs.append(stage.log)
                self._save_failed_run(logs)
                raise
            logs.append(stage.log)
        self._save_rejected_rows()
        return self.store.save_run_log(logs, self.process.statistics, self.validate.rejected)

    def _save_rejected_rows(self):
        """Error log: every row Validate rejected, with the reason."""
        path = os.path.join(self.output_dir, "rejected_rows.csv")
        with open(path, "w", newline="", encoding="utf-8") as file:
            writer = csv.DictWriter(file, fieldnames=["row", "student_id", "reason"])
            writer.writeheader()
            writer.writerows(self.validate.rejected)

    def _save_failed_run(self, logs):
        os.makedirs(self.output_dir, exist_ok=True)
        done = {log["stage"] for log in logs}
        for stage in self.stages:
            if stage.name not in done:
                logs.append({"stage": stage.name, "status": "skipped", "records_in": 0,
                             "records_out": 0, "errors": 0, "error_messages": [], "run_time_ms": 0})
        with open(os.path.join(self.output_dir, "last_run.json"), "w", encoding="utf-8") as file:
            json.dump({"run_id": None, "stages": logs, "statistics": {}, "rejected_rows": []}, file, indent=2)


def run_pipeline(csv_path=DEFAULT_CSV_PATH, db_path=DEFAULT_DB_PATH,
                 output_dir=DEFAULT_OUTPUT_DIR, criteria=None):
    """Use this from Flask (e.g. the CSV upload endpoint). Returns the run summary dict."""
    return Pipeline(csv_path, db_path, output_dir, criteria).run()


def format_run_time(ms):
    """0.42 -> '0.42 ms', 1234.5 -> '1 s 234 ms' (uses // and %)."""
    if ms < 1000:
        return f"{ms:.2f} ms"
    whole_ms = int(ms)
    return f"{whole_ms // 1000} s {whole_ms % 1000} ms"


def print_summary(summary):
    print("\nPipeline run", summary["run_id"])
    print("Stage".ljust(10), "Status".ljust(8), "In".rjust(4), "Out".rjust(4), "Errors".rjust(7), "  Time")
    for log in summary["stages"]:
        print(log["stage"].ljust(10), log["status"].ljust(8), str(log["records_in"]).rjust(4),
              str(log["records_out"]).rjust(4), str(log["errors"]).rjust(7), " ", format_run_time(log["run_time_ms"]))
    for log in summary["stages"]:
        for message in log["error_messages"]:
            print(f"  [{log['stage']}] {message}")
    stats = summary["statistics"]
    print(f"\nClass statistics: {stats['count']} students, average {stats['average']}%, "
          f"highest {stats['highest']}%, lowest {stats['lowest']}%, pass rate {stats['pass_rate']}%")
    print("Grade report saved to", summary["report_file"])


def main(argv=None):
    parser = argparse.ArgumentParser(description="CS-01 grade pipeline")
    parser.add_argument("--csv", default=DEFAULT_CSV_PATH)
    parser.add_argument("--interactive", action="store_true")
    args = parser.parse_args(argv)

    csv_path = args.csv
    if args.interactive:
        typed = input(f"Scores CSV path [{csv_path}]: ").strip()
        if typed:
            csv_path = typed

    try:
        summary = run_pipeline(csv_path)
    except PipelineError as error:
        print("Pipeline failed:", error)
        return 1
    print_summary(summary)
    return 0

if __name__ == "__main__":
    sys.exit(main())