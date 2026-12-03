from datetime import date
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from app import MissionController
from draw_storage import DailyDraw, MissionRecord, open_database
from missions import Mission
from title_system import (
    DEFAULT_TITLES_V1,
    earned_titles,
    delete_title,
    list_title_definitions,
    load_selected_title,
    save_selected_title,
    save_title,
)


class TitleSystemTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "titles.sqlite3"

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_title_catalog_seeds_once_and_supports_admin_crud(self):
        first_read = list_title_definitions(self.db_path)
        self.assertEqual(len(first_read), 50)
        self.assertEqual(len(list_title_definitions(self.db_path)), 50)

        title_id = save_title(
            "", "새 칭호", "두 번 완료하면 획득", "total", 2, self.db_path
        )
        save_selected_title(title_id, self.db_path)
        self.assertEqual(load_selected_title(self.db_path), title_id)

        save_title(
            title_id, "수정된 칭호", "세 번 완료하면 획득", "total", 3, self.db_path
        )
        updated = next(
            title for title in list_title_definitions(self.db_path)
            if title["id"] == title_id
        )
        self.assertEqual(updated["name"], "수정된 칭호")
        self.assertEqual(updated["threshold"], 3)

        delete_title(title_id, self.db_path)
        self.assertEqual(load_selected_title(self.db_path), "")

    def test_existing_catalog_upgrade_adds_titles_and_preserves_custom_entries(self):
        with open_database(self.db_path) as connection:
            connection.execute("""
                CREATE TABLE title_catalog (
                    position INTEGER PRIMARY KEY,
                    title_id TEXT UNIQUE NOT NULL,
                    name TEXT NOT NULL,
                    description TEXT NOT NULL,
                    metric TEXT NOT NULL,
                    threshold INTEGER NOT NULL CHECK (threshold > 0)
                )
            """)
            connection.execute("""
                CREATE TABLE title_catalog_meta (
                    name TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                )
            """)
            connection.executemany(
                "INSERT INTO title_catalog "
                "(position, title_id, name, description, metric, threshold) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                [
                    (position, *title)
                    for position, title in enumerate(DEFAULT_TITLES_V1, start=1)
                ],
            )
            connection.execute(
                "INSERT INTO title_catalog_meta (name, value) "
                "VALUES ('default-titles-v1', '1')"
            )
            connection.execute(
                "INSERT INTO title_catalog VALUES (14, 'custom', '내 칭호', '설명', 'total', 2)"
            )

        upgraded = list_title_definitions(self.db_path)
        self.assertEqual(len(upgraded), 51)
        self.assertEqual(upgraded[13]["id"], "custom")
        self.assertEqual(len(list_title_definitions(self.db_path)), 51)

    def test_earned_titles_evaluate_total_streak_hard_and_monthly_conditions(self):
        records = [
            MissionRecord(
                DailyDraw(date(2026, 5, day), Mission(
                    f"mission-{day}", f"미션 {day}",
                    "어려움" if day == 2 else "쉬움",
                )),
                True,
            )
            for day in (1, 2)
        ]
        definitions = [
            {
                "id": metric,
                "name": metric,
                "description": metric,
                "metric": metric,
                "threshold": 2,
                "position": index,
            }
            for index, metric in enumerate(("total", "streak", "hard", "monthly"))
        ]

        earned = earned_titles(records, definitions)

        self.assertEqual(
            {title["id"] for title in earned},
            {"total", "streak", "monthly"},
        )
        self.assertTrue(all(title["earnedOn"] == "2026-05-02" for title in earned))


class MissionControllerTitleTests(unittest.TestCase):
    def test_nickname_is_trimmed_persisted_and_limited(self):
        class MemorySettings:
            def __init__(self):
                self.values = {}

            def value(self, key, default=None, type=None):
                return self.values.get(key, default)

            def setValue(self, key, value):
                self.values[key] = value

        settings = MemorySettings()
        with (
            patch("app.QSettings", return_value=settings),
            patch("app.AndroidUpdater"),
            patch("app.PhotoVerifier"),
            patch("app.TeamController"),
            patch.object(MissionController, "refresh"),
        ):
            controller = MissionController()
            self.assertEqual(controller.nickname, "")
            self.assertFalse(controller.setNickname("   "))
            self.assertTrue(controller.setNickname("  미션왕  "))
            self.assertEqual(controller.nickname, "미션왕")
            self.assertEqual(settings.values["profile/nickname"], "미션왕")
            reopened = MissionController()
            self.assertEqual(reopened.nickname, "미션왕")
            self.assertFalse(controller.setNickname("가" * 21))
            self.assertEqual(controller.nickname, "미션왕")

    def test_title_management_requires_admin_and_selection_requires_unlock(self):
        with patch.object(MissionController, "refresh"):
            controller = MissionController()

        self.assertIn("관리자", controller.saveTitle("", "새 칭호", "", "total", 1))
        self.assertIn("관리자", controller.deleteTitle("title-id"))

        controller._earned_titles = [{"id": "earned", "name": "획득 칭호"}]
        with patch("app.save_selected_title") as save_selected:
            controller.setSelectedTitle("locked")
            save_selected.assert_not_called()
            controller.setSelectedTitle("earned")
            save_selected.assert_called_once_with("earned")
        self.assertEqual(controller.selectedTitleId, "earned")


if __name__ == "__main__":
    unittest.main()
