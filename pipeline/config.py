"""Grading criteria: weights, passing grade and transmutation table.

The values are NOT hard-coded in the formulas. They are loaded from
config/grading_criteria.json, so the instructor can change them.
"""
import json
import os

DEFAULT_CRITERIA_PATH = os.path.join("config", "grading_criteria.json")

# Default values (common PH college practice). Confirm with the instructor.
DEFAULT_CRITERIA = {
    "weights": {"class_standing": 30, "exam": 40, "project": 30},
    "term_weights": {"midterm": 50, "final": 50},
    "passing_percentage": 75,
    "max_score": 100,
}

# Tuple of (lowest percentage, grade). Checked from the top down.
TRANSMUTATION_TABLE = (
    (97, 1.00),
    (94, 1.25),
    (91, 1.50),
    (88, 1.75),
    (85, 2.00),
    (82, 2.25),
    (79, 2.50),
    (76, 2.75),
    (75, 3.00),
)
FAILING_GRADE = 5.00


class GradingCriteria:
    """Holds the grading settings and checks that they make sense."""

    def __init__(self, weights=None, term_weights=None, passing_percentage=75, max_score=100):
        self.weights = dict(weights or DEFAULT_CRITERIA["weights"])
        self.term_weights = dict(term_weights or DEFAULT_CRITERIA["term_weights"])
        self.passing_percentage = passing_percentage
        self.max_score = max_score
        self.validate()

    def validate(self):
        from pipeline.exceptions import InvalidWeightError

        for group in (self.weights, self.term_weights):
            if any(value < 0 for value in group.values()):
                raise InvalidWeightError(f"Weights cannot be negative: {group}")
            total = sum(group.values())
            if total != 100:
                raise InvalidWeightError(f"Weights must add up to 100, got {total}: {group}")

    @classmethod
    def from_dict(cls, data):
        return cls(
            weights=data.get("weights"),
            term_weights=data.get("term_weights"),
            passing_percentage=data.get("passing_percentage", 75),
            max_score=data.get("max_score", 100),
        )

    @classmethod
    def load(cls, path=DEFAULT_CRITERIA_PATH):
        """Read the criteria from a JSON file, or use the defaults if it is missing."""
        if not os.path.exists(path):
            return cls.from_dict(DEFAULT_CRITERIA)
        with open(path, encoding="utf-8") as file:
            return cls.from_dict(json.load(file))
