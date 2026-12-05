from datetime import date
import unittest
from unittest.mock import patch

from app import MissionController


class HistorySummaryTests(unittest.TestCase):
    def test_period_summaries_and_navigation(self):
        records = [
            {"date": "2025-01-05", "completed": True, "missionType": "personal"},
            {"date": "2025-01-05", "completed": False, "missionType": "team"},
            {"date": "2025-02-02", "completed": True},
            {"date": "2026-01-01", "completed": False},
        ]
        with patch.object(MissionController, "refresh"):
            controller = MissionController()
        controller._month = date(2025, 1, 1)
        controller._records = records

        self.assertEqual([row["missionType"] for row in controller.monthRecords], ["personal", "team"])
        self.assertEqual(controller.monthSummary, {
            "total": 2, "completed": 1, "completionRate": 50,
        })
        self.assertEqual(controller.yearSummary, {
            "total": 3, "completed": 2, "completionRate": 67,
        })
        self.assertEqual(controller.yearMonths[1], {
            "month": 2, "total": 1, "completed": 1, "completionRate": 100,
        })

        controller.changeYear(1)
        self.assertEqual(controller.yearTitle, "2026년")
        self.assertEqual(controller.yearSummary["total"], 1)

        controller.selectMonth(12)
        self.assertEqual(controller.monthTitle, "2026년 12월")
        self.assertEqual(controller.monthSummary["total"], 0)


if __name__ == "__main__":
    unittest.main()
