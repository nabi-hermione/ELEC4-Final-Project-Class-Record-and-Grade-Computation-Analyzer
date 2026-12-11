"""Tests for the grade formulas: transmutation, remarks, weights, statistics."""
import unittest

from pipeline.config import GradingCriteria
from pipeline.exceptions import InvalidWeightError
from pipeline.grades import (average, class_statistics, final_percentage, recursive_sum,
                             remark, round_half_up, term_percentage, transmute)


class TestTransmutation(unittest.TestCase):
    def test_every_row_of_the_table(self):
        cases = [(100, 1.00), (97, 1.00), (96, 1.25), (94, 1.25), (93, 1.50), (91, 1.50),
                 (90, 1.75), (88, 1.75), (87, 2.00), (85, 2.00), (84, 2.25), (82, 2.25),
                 (81, 2.50), (79, 2.50), (78, 2.75), (76, 2.75), (75, 3.00), (74, 5.00), (0, 5.00)]
        for percentage, grade in cases:
            with self.subTest(percentage=percentage):
                self.assertEqual(transmute(percentage), grade)

    def test_boundary_rounds_half_up(self):
        self.assertEqual(transmute(74.5), 3.00)   # rounds to 75: passed
        self.assertEqual(transmute(74.49), 5.00)  # rounds to 74: failed
        self.assertEqual(round_half_up(96.5), 97)


class TestRemark(unittest.TestCase):
    def test_passed_and_failed(self):
        self.assertEqual(remark(1.00), "Passed")
        self.assertEqual(remark(3.00), "Passed")
        self.assertEqual(remark(5.00), "Failed")

    def test_no_grade_is_incomplete(self):
        self.assertEqual(remark(None), "INC")


class TestFormulas(unittest.TestCase):
    def setUp(self):
        self.criteria = GradingCriteria()  # defaults: 30 / 40 / 30 and 50 / 50

    def test_known_scores_give_known_grade(self):
        # class standing 80, exam 90, project 70 -> 24 + 36 + 21 = 81
        midterm = term_percentage(80, 90, 70, self.criteria.weights)
        self.assertAlmostEqual(midterm, 81.0)
        # final term 89 -> (81 + 89) / 2 = 85 -> 2.00 Passed
        overall = final_percentage(midterm, 89, self.criteria.term_weights)
        self.assertAlmostEqual(overall, 85.0)
        self.assertEqual(transmute(overall), 2.00)
        self.assertEqual(remark(transmute(overall)), "Passed")

    def test_custom_weights_change_the_result(self):
        criteria = GradingCriteria(weights={"class_standing": 40, "exam": 40, "project": 20},
                                   term_weights={"midterm": 40, "final": 60})
        self.assertAlmostEqual(term_percentage(100, 50, 0, criteria.weights), 60.0)
        self.assertAlmostEqual(final_percentage(70, 80, criteria.term_weights), 76.0)

    def test_perfect_and_zero_scores(self):
        self.assertAlmostEqual(term_percentage(100, 100, 100, self.criteria.weights), 100.0)
        self.assertAlmostEqual(term_percentage(0, 0, 0, self.criteria.weights), 0.0)


class TestRecursion(unittest.TestCase):
    def test_recursive_sum_nested_lists(self):
        self.assertEqual(recursive_sum([90, [80, 70], [[60]]]), 300)

    def test_recursive_sum_empty_list_is_base_case(self):
        self.assertEqual(recursive_sum([]), 0)

    def test_average_of_nested_scores(self):
        self.assertAlmostEqual(average([90, [80, 70]]), 80.0)
        self.assertEqual(average([]), 0.0)


class TestGradingCriteria(unittest.TestCase):
    def test_weights_must_total_100(self):
        with self.assertRaises(InvalidWeightError):
            GradingCriteria(weights={"class_standing": 30, "exam": 40, "project": 20})

    def test_negative_weight_is_rejected(self):
        with self.assertRaises(InvalidWeightError):
            GradingCriteria(term_weights={"midterm": 120, "final": -20})

    def test_missing_file_uses_defaults(self):
        criteria = GradingCriteria.load("does/not/exist.json")
        self.assertEqual(criteria.weights["exam"], 40)
        self.assertEqual(criteria.passing_percentage, 75)


class TestClassStatistics(unittest.TestCase):
    def test_statistics(self):
        results = [{"final_percentage": 90.0, "remark": "Passed"},
                   {"final_percentage": 80.0, "remark": "Passed"},
                   {"final_percentage": 70.0, "remark": "Failed"}]
        stats = class_statistics(results)
        self.assertEqual(stats["count"], 3)
        self.assertEqual(stats["average"], 80.0)
        self.assertEqual(stats["highest"], 90.0)
        self.assertEqual(stats["lowest"], 70.0)
        self.assertEqual(stats["passed"], 2)
        self.assertAlmostEqual(stats["pass_rate"], 66.67)

    def test_empty_class(self):
        self.assertEqual(class_statistics([])["count"], 0)

if __name__ == "__main__":
    unittest.main()