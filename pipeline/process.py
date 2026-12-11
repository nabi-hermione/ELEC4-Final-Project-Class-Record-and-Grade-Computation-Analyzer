"""Stage 4. Process: compute each student's grade, then the class statistics."""
from pipeline.base import PipelineStage
from pipeline.config import GradingCriteria
from pipeline.grades import (average, class_statistics, final_percentage, remark,
                             term_percentage, transmute)


class StudentGrade:
    """One student's computed grade (a class with a constructor and methods)."""

    def __init__(self, row, criteria):
        self.student_id = row["student_id"]
        self.last_name = row["last_name"]
        self.first_name = row["first_name"]
        self.section = row.get("section", "")
        self._row = row
        self._criteria = criteria

    def term(self, prefix):
        """prefix is 'mid' or 'fin'. Returns the weighted % for that term."""
        class_standing = average(self._row[f"{prefix}_quizzes"])
        return term_percentage(class_standing,
                               self._row[f"{prefix}_exam"],
                               self._row[f"{prefix}_project"],
                               self._criteria.weights)

    def compute(self):
        midterm = self.term("mid")
        final_term = self.term("fin")
        overall = final_percentage(midterm, final_term, self._criteria.term_weights)
        grade = transmute(overall)
        return {
            "student_id": self.student_id,
            "last_name": self.last_name,
            "first_name": self.first_name,
            "section": self.section,
            "midterm_percentage": round(midterm, 2),
            "final_term_percentage": round(final_term, 2),
            "final_percentage": round(overall, 2),
            "grade": grade,
            "remark": remark(grade),
        }


class ProcessStage(PipelineStage):
    name = "Process"

    def __init__(self, criteria=None):
        super().__init__()
        self.criteria = criteria or GradingCriteria.load()
        self.statistics = {}

    def run(self, records):
        if not isinstance(records, list):
            raise TypeError("ProcessStage expects a list of rows")
        results = [StudentGrade(row, self.criteria).compute() for row in records]
        results.sort(key=lambda r: (r["last_name"], r["first_name"]))
        self.statistics = class_statistics(results)
        return results