from datetime import date
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from app import MissionController
from draw_storage import (
    DailyDraw,
    list_records,
    mark_completed,
    replace_draw,
    save_draw,
)
from missions import Mission


class DrawStorageTests(unittest.TestCase):
    def test_replace_draw_resets_completion_and_rejects_stale_records(self):
        with tempfile.TemporaryDirectory() as directory:
            db_path = Path(directory) / "draws.sqlite3"
            day = date(2026, 12, 1)
            original = DailyDraw(day, Mission("original", "기존 미션", "쉬움"))
            replacement = DailyDraw(
                day, Mission("replacement", "새 미션", "어려움")
            )
            save_draw(original, db_path)
            mark_completed(original, db_path)

            replace_draw(replacement, "original", db_path)
            record = list_records(db_path)[0]
            self.assertEqual(record.draw, replacement)
            self.assertFalse(record.completed)

            with self.assertRaises(ValueError):
                replace_draw(original, "original", db_path)

    def test_reroll_requires_admin_and_uses_selected_difficulty(self):
        with patch.object(MissionController, "refresh"):
            controller = MissionController()
        current_day = date.today()
        current = Mission("current", "현재 미션", "보통")
        alternative = Mission("alternative", "대체 미션", "어려움")
        controller._today = current_day
        controller._daily = {"missionId": current.id, "difficulty": current.difficulty}

        with patch("app.replace_draw") as replace:
            controller.rerollToday("어려움")
            self.assertIn("관리자", controller.error)
            replace.assert_not_called()

            controller._admin_unlocked = True
            with patch("app.active_missions", return_value=[current, alternative]), \
                    patch.object(controller, "refresh"):
                controller.rerollToday("어려움")

        replace.assert_called_once_with(
            DailyDraw(current_day, alternative),
            current.id,
        )


if __name__ == "__main__":
    unittest.main()
