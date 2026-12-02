import unittest

from monthly_history import group_records_by_month, group_records_by_year


class GroupRecordsByMonthTests(unittest.TestCase):
    def test_records_are_separated_by_year_and_month(self):
        records = {
            "2026-11-30": {"mission": "끝", "completed": True},
            "2026-10-12": {"mission": "가을", "completed": False},
            "2025-11-30": {"mission": "작년", "completed": True},
            "2026-11-01": {"mission": "시작", "completed": False},
        }

        grouped = group_records_by_month(records)

        self.assertEqual(list(grouped), [(2026, 11), (2026, 10), (2025, 11)])
        self.assertEqual(
            grouped[(2026, 11)],
            {
                "2026-11-30": {"mission": "끝", "completed": True},
                "2026-11-01": {"mission": "시작", "completed": False},
            },
        )

    def test_empty_history_has_no_months(self):
        self.assertEqual(group_records_by_month({}), {})

    def test_year_summary_aggregates_months_and_completion_counts(self):
        records = {
            "2026-11-30": {"completed": True},
            "2026-11-12": {"completed": False},
            "2026-10-12": {"completed": True},
            "2025-11-30": {"completed": True},
        }

        grouped = group_records_by_year(records)

        self.assertEqual(
            grouped[2026],
            {
                11: {"completed": 1, "total": 2},
                10: {"completed": 1, "total": 1},
            },
        )
        self.assertEqual(grouped[2025], {11: {"completed": 1, "total": 1}})


if __name__ == "__main__":
    unittest.main()
