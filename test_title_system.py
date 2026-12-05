from datetime import date, timedelta
import os
import tempfile
import unittest
from unittest.mock import patch

from draw_storage import DailyDraw, MissionRecord
from missions import Mission
from title_system import (
    delete_title,
    earned_titles,
    list_title_definitions,
    load_selected_title,
    save_selected_title,
    save_title,
)
from app import MissionController


def make_record(day, difficulty="보통", completed=True):
    mission = Mission(f"test-{day.isoformat()}", "칭호 테스트 미션", difficulty)
    return MissionRecord(DailyDraw(day, mission), completed)


class TitleSystemTests(unittest.TestCase):
    def test_unlocks_milestones_and_orders_by_earned_date(self):
        records = [
            make_record(
                date(2026, 1, 1) + timedelta(days=offset),
                "어려움" if offset < 10 else "보통",
            )
            for offset in range(30)
        ]

        titles = earned_titles(records)
        title_ids = {title["id"] for title in titles}
        self.assertTrue({
            "completed-1", "completed-10", "completed-30",
            "streak-3", "streak-7", "streak-30",
            "hard-1", "hard-10",
            "monthly-10", "monthly-20", "monthly-25",
        }.issubset(title_ids))
        self.assertNotIn("completed-100", title_ids)
        self.assertNotIn("hard-30", title_ids)
        self.assertEqual(titles[-1]["id"], "streak-30")

    def test_monthly_milestones_reset_at_month_boundary(self):
        records = [
            make_record(date(2026, 1, 1) + timedelta(days=offset))
            for offset in range(15)
        ] + [
            make_record(date(2026, 2, 1) + timedelta(days=offset))
            for offset in range(15)
        ]

        title_ids = {title["id"] for title in earned_titles(records)}
        self.assertIn("monthly-10", title_ids)
        self.assertNotIn("monthly-20", title_ids)
        self.assertNotIn("streak-30", title_ids)

    def test_selection_persists_and_can_return_to_automatic(self):
        handle, db_path = tempfile.mkstemp(suffix=".sqlite3")
        os.close(handle)
        try:
            self.assertEqual(load_selected_title(db_path), "")
            save_selected_title("streak-7", db_path)
            self.assertEqual(load_selected_title(db_path), "streak-7")
            save_selected_title("", db_path)
            self.assertEqual(load_selected_title(db_path), "")
        finally:
            if os.path.exists(db_path):
                os.unlink(db_path)

    def test_title_catalog_crud_recalculates_earned_titles(self):
        handle, db_path = tempfile.mkstemp(suffix=".sqlite3")
        os.close(handle)
        try:
            defaults = list_title_definitions(db_path)
            self.assertEqual(len(defaults), 13)

            title_id = save_title(
                "", "테스트 칭호", "누적 완료 5회", "total", 5, db_path
            )
            records = [
                make_record(date(2026, 3, 1) + timedelta(days=offset))
                for offset in range(5)
            ]
            definitions = list_title_definitions(db_path)
            self.assertIn(
                title_id,
                {title["id"] for title in earned_titles(records, definitions)},
            )

            save_title(
                title_id, "수정 칭호", "어려움 2회", "hard", 2, db_path
            )
            hard_records = [
                make_record(
                    date(2026, 3, 1) + timedelta(days=offset),
                    difficulty="어려움" if offset < 2 else "보통",
                )
                for offset in range(5)
            ]
            definitions = list_title_definitions(db_path)
            earned_ids = {
                title["id"] for title in earned_titles(hard_records, definitions)
            }
            self.assertIn(title_id, earned_ids)
            self.assertEqual(
                next(title for title in definitions if title["id"] == title_id)["name"],
                "수정 칭호",
            )

            save_selected_title(title_id, db_path)
            delete_title(title_id, db_path)
            self.assertNotIn(
                title_id,
                {title["id"] for title in list_title_definitions(db_path)},
            )
            self.assertEqual(load_selected_title(db_path), "")

            with self.assertRaises(ValueError):
                save_title("", "월간 불가능", "", "monthly", 32, db_path)
            with self.assertRaises(ValueError):
                save_title("", "첫걸음", "", "total", 2, db_path)

            for title in list_title_definitions(db_path):
                delete_title(title["id"], db_path)
            self.assertEqual(list_title_definitions(db_path), [])
        finally:
            if os.path.exists(db_path):
                os.unlink(db_path)

    def test_controller_shows_latest_by_default_and_allows_selection(self):
        records = [
            make_record(date(2026, 1, 1) + timedelta(days=offset))
            for offset in range(7)
        ]
        with patch.object(MissionController, "refresh"):
            controller = MissionController()
        controller._earned_titles = earned_titles(records)

        self.assertEqual(controller.currentTitle["id"], "streak-7")
        with patch("app.save_selected_title") as save_title:
            controller.setSelectedTitle("completed-1")

        save_title.assert_called_once_with("completed-1")
        self.assertEqual(controller.currentTitle["id"], "completed-1")

    def test_title_catalog_management_requires_admin(self):
        with patch.object(MissionController, "refresh"):
            controller = MissionController()

        self.assertIn(
            "관리자",
            controller.saveTitle("", "새 칭호", "설명", "total", 1),
        )
        self.assertIn("관리자", controller.deleteTitle("completed-1"))


if __name__ == "__main__":
    unittest.main()
