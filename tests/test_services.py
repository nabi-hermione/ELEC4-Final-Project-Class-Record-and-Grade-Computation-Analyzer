import unittest
from unittest.mock import Mock, patch

import requests

from services.charts import (
    ChartServiceError,
    generate_grade_distribution_chart,
)


class TestChartService(unittest.TestCase):

    def setUp(self):
        generate_grade_distribution_chart.cache_clear()

    def tearDown(self):
        generate_grade_distribution_chart.cache_clear()

    @patch("services.charts.requests.get")
    def test_generate_chart_success(self, mock_get):
        mock_response = Mock()
        mock_response.content = b"fake-png-image"
        mock_get.return_value = mock_response

        result = generate_grade_distribution_chart(
            ("90-100", "85-89", "75-84"),
            (4, 12, 10),
        )

        self.assertEqual(result, b"fake-png-image")
        mock_get.assert_called_once()

        _, kwargs = mock_get.call_args
        self.assertEqual(kwargs["timeout"], 5)
        mock_response.raise_for_status.assert_called_once()

    @patch("services.charts.requests.get")
    def test_generate_chart_api_failure(self, mock_get):
        mock_get.side_effect = requests.Timeout("Connection timed out")

        with self.assertRaises(ChartServiceError):
            generate_grade_distribution_chart(
                ("90-100", "85-89"),
                (4, 12),
            )

    @patch("services.charts.requests.get")
    def test_generate_chart_http_error(self, mock_get):
        mock_response = Mock()
        mock_response.raise_for_status.side_effect = (
            requests.HTTPError("Server error")
        )
        mock_get.return_value = mock_response

        with self.assertRaises(ChartServiceError):
            generate_grade_distribution_chart(
                ("90-100", "85-89"),
                (4, 12),
            )

    @patch("services.charts.requests.get")
    def test_generate_chart_uses_cache(self, mock_get):
        mock_response = Mock()
        mock_response.content = b"cached-png"
        mock_get.return_value = mock_response

        first_result = generate_grade_distribution_chart(
            ("90-100", "85-89"),
            (4, 12),
        )
        second_result = generate_grade_distribution_chart(
            ("90-100", "85-89"),
            (4, 12),
        )

        self.assertEqual(first_result, second_result)
        mock_get.assert_called_once()

    def test_invalid_chart_data(self):
        with self.assertRaises(ValueError):
            generate_grade_distribution_chart(
                ("90-100", "85-89"),
                (4,),
            )


if __name__ == "__main__":
    unittest.main()
