import json
from functools import lru_cache

import requests


QUICKCHART_URL = "https://quickchart.io/chart"
REQUEST_TIMEOUT = 5


class ChartServiceError(Exception):
    """Raised when the external chart service cannot generate a chart."""


@lru_cache(maxsize=32)
def generate_grade_distribution_chart(labels, values):
    """
    Generate and cache a grade distribution chart.

    Args:
        labels: Tuple of grade range labels.
        values: Tuple of student counts for each range.

    Returns:
        PNG image data as bytes.
    """
    if not labels or len(labels) != len(values):
        raise ValueError("Labels and values must have matching entries.")

    chart_config = {
        "type": "bar",
        "data": {
            "labels": list(labels),
            "datasets": [
                {
                    "label": "Number of Students",
                    "data": list(values),
                    "backgroundColor": "#3157d5",
                }
            ],
        },
        "options": {
            "plugins": {
                "title": {
                    "display": True,
                    "text": "Grade Distribution",
                }
            },
            "scales": {
                "y": {
                    "beginAtZero": True,
                    "ticks": {"precision": 0},
                }
            },
        },
    }

    try:
        response = requests.get(
            QUICKCHART_URL,
            params={
                "c": json.dumps(chart_config),
                "format": "png",
            },
            timeout=REQUEST_TIMEOUT,
        )
        response.raise_for_status()

        if not response.content:
            raise ChartServiceError(
                "The chart service returned an empty image."
            )

        return response.content

    except requests.RequestException as error:
        raise ChartServiceError(
            "Unable to generate the chart right now. Please try again later."
        ) from error
