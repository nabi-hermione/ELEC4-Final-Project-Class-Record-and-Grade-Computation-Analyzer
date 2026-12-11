"""Stage 2. Validate: reject rows with missing fields or bad scores."""
from pipeline.base import PipelineStage
from pipeline.exceptions import InvalidScoreError, MissingFieldError

REQUIRED_FIELDS = ("student_id", "last_name", "first_name")
QUIZ_FIELDS = ("mid_quizzes", "fin_quizzes")          # many scores, split by ";"
SCORE_FIELDS = ("mid_exam", "mid_project", "fin_exam", "fin_project")


def parse_score(field, value, max_score=100):
    """Turn text like ' 85 ' into 85.0. Raise InvalidScoreError if it is bad."""
    text = str(value).strip()
    if text == "":
        raise MissingFieldError(field)
    try:
        score = float(text)
    except ValueError:
        raise InvalidScoreError(field, value, max_score)
    if score < 0 or score > max_score:
        raise InvalidScoreError(field, value, max_score)
    return score


def validate_row(row, max_score=100):
    """Check one row. Return a new row with scores as numbers, or raise an error."""
    row_number = row.get("_row")
    for field in REQUIRED_FIELDS:
        if str(row.get(field) or "").strip() == "":
            raise MissingFieldError(field, row_number)

    valid = dict(row)
    for field in QUIZ_FIELDS:
        raw = str(row.get(field) or "")
        parts = [part for part in raw.split(";") if part.strip() != ""]
        if not parts:
            raise MissingFieldError(field, row_number)
        valid[field] = [parse_score(field, part, max_score) for part in parts]
    for field in SCORE_FIELDS:
        valid[field] = parse_score(field, row.get(field) or "", max_score)
    return valid


class ValidateStage(PipelineStage):
    name = "Validate"

    def __init__(self, max_score=100):
        super().__init__()
        self.max_score = max_score
        self.rejected = []   # bad rows and why, for the error log

    def run(self, records):
        if not isinstance(records, list):
            raise TypeError("ValidateStage expects a list of rows")
        self.rejected = []
        valid_rows = []
        for row in records:
            try:
                valid_rows.append(validate_row(row, self.max_score))
            except (MissingFieldError, InvalidScoreError) as error:
                reason = f"Row {row.get('_row', '?')}: {error}"
                self.add_error(reason)
                self.rejected.append({"row": row.get("_row"), "student_id": row.get("student_id", ""), "reason": str(error)})
                continue   # skip the bad row, keep checking the rest
        return valid_rows