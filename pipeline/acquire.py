"""Stage 1. Acquire: read the scores CSV into a list of dictionaries."""
import csv
import os

from pipeline.base import PipelineStage
from pipeline.exceptions import DataSourceError

DEFAULT_CSV_PATH = os.path.join("data", "raw", "scores.csv")


class AcquireStage(PipelineStage):
    name = "Acquire"

    def __init__(self, csv_path=DEFAULT_CSV_PATH):
        super().__init__()
        self.csv_path = csv_path

    def run(self, records=None):
        """Ignore the input and read the rows from the CSV file."""
        rows = []
        file = None
        try:
            file = open(self.csv_path, newline="", encoding="utf-8-sig")
            reader = csv.DictReader(file)
            for line_number, row in enumerate(reader, start=2):  # line 1 is the header
                row["_row"] = line_number
                rows.append(row)
        except FileNotFoundError:
            raise DataSourceError(f"Scores file not found: {self.csv_path}")
        else:
            if not rows:
                raise DataSourceError(f"Scores file has no data rows: {self.csv_path}")
        finally:
            if file is not None:
                file.close()
        return rows