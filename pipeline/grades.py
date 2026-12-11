"""Grade formulas used by the Process stage. Plain functions, easy to test."""
from pipeline.config import FAILING_GRADE, TRANSMUTATION_TABLE


def recursive_sum(values):
    """Add up numbers, even inside nested lists. Example: [90, [80, 70]] -> 240.

    Base case: an empty list returns 0, so the recursion stops.
    """
    if not values:
        return 0
    first = values[0]
    rest = values[1:]
    if isinstance(first, (list, tuple)):
        return recursive_sum(first) + recursive_sum(rest)
    return first + recursive_sum(rest)


def average(values):
    """Average of a (possibly nested) list of scores."""
    count = len(flatten(values))
    if count == 0:
        return 0.0
    return recursive_sum(values) / count


def flatten(values):
    items = []
    for value in values:
        if isinstance(value, (list, tuple)):
            items.extend(flatten(value))
        else:
            items.append(value)
    return items


def term_percentage(class_standing, exam, project, weights):
    """Weighted percentage for one term. weights are whole percents, e.g. 30, 40, 30."""
    total = (class_standing * weights["class_standing"]
             + exam * weights["exam"]
             + project * weights["project"])
    return total / 100


def final_percentage(midterm, final, term_weights):
    """Final = midterm and final term combined, 50/50 by default."""
    return (midterm * term_weights["midterm"] + final * term_weights["final"]) / 100


def round_half_up(number):
    """Round 74.5 up to 75. (Python's round() uses banker's rounding: round(74.5) = 74.)

    // is floor division: (74.5 + 0.5) // 1 = 75.0
    """
    return int((number + 0.5) // 1)


def transmute(percentage, table=TRANSMUTATION_TABLE):
    """Turn a percentage (0-100) into a 1.00-5.00 grade using the table."""
    whole = round_half_up(percentage)
    index = 0
    grade = FAILING_GRADE
    while index < len(table):
        lowest, table_grade = table[index]
        if whole >= lowest:
            grade = table_grade
            break
        index += 1
    return grade


def remark(grade):
    """1.00 to 3.00 is Passed, 5.00 is Failed, no grade yet is INC (incomplete)."""
    if grade is None:
        return "INC"
    elif grade <= 3.00:
        return "Passed"
    else:
        return "Failed"


def class_statistics(results):
    """Average, highest, lowest, standard deviation and pass rate of the class."""
    if not results:
        return {"count": 0, "average": 0.0, "highest": 0.0, "lowest": 0.0,
                "std_dev": 0.0, "passed": 0, "failed": 0, "pass_rate": 0.0}
    percents = [r["final_percentage"] for r in results]
    count = len(percents)
    mean = sum(percents) / count
    variance = sum((p - mean) ** 2 for p in percents) / count
    passed = sum(1 for r in results if r["remark"] == "Passed")
    return {
        "count": count,
        "average": round(mean, 2),
        "highest": round(max(percents), 2),
        "lowest": round(min(percents), 2),
        "std_dev": round(variance ** 0.5, 2),
        "passed": passed,
        "failed": count - passed,
        "pass_rate": round(passed / count * 100, 2),
    }