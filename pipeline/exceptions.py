"""Custom exceptions for the grade pipeline.

All of them inherit from PipelineError, so code can catch every
pipeline problem with one `except PipelineError`.
"""


class PipelineError(Exception):
    """Base class for every error raised by the pipeline."""


class DataSourceError(PipelineError):
    """The scores CSV is missing, empty or cannot be read."""


class MissingFieldError(PipelineError):
    """A required column (like student_id) is blank or missing."""

    def __init__(self, field, row_number=None):
        self.field = field
        self.row_number = row_number
        super().__init__(f"Missing required field '{field}'")


class InvalidScoreError(PipelineError):
    """A score is not a number, or is outside 0 to the max score."""

    def __init__(self, field, value, max_score=100):
        self.field = field
        self.value = value
        super().__init__(f"Score for '{field}' must be 0 to {max_score}, got '{value}'")


class InvalidWeightError(PipelineError):
    """Grading weights are negative or do not add up to 100%."""
