import unittest
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from app import MissionController
from draw_storage import DailyDraw, list_records, photo_path, register_photo, replace_draw, save_draw
from missions import Mission


class ImageVerificationCompletionTests(unittest.TestCase):
    def setUp(self):
        with patch("app.list_records", return_value=[]), patch("app.list_catalog", return_value=[]):
            self.controller = MissionController()
        self.draw = DailyDraw(date.today(), Mission("test-mission", "책 10쪽 읽기", "쉬움"))
        self.controller._today = self.draw.date
        self.controller._daily = {"completed": False}

    def test_photo_is_saved_with_its_draw_and_replaced_draws_are_rejected(self):
        with TemporaryDirectory() as folder:
            database = Path(folder) / "evidence.sqlite3"
            save_draw(self.draw, database)
            replacement = DailyDraw(self.draw.date, Mission("new-mission", "산책하기", "쉬움"))
            replace_draw(replacement, self.draw.mission.id, database)
            jpeg = b"\xff\xd8\xff\xd9"
            self.assertFalse(register_photo(self.draw, jpeg, database))
            self.assertFalse(photo_path(self.draw, database).exists())
            self.assertTrue(register_photo(replacement, jpeg, database))
            self.assertTrue(list_records(database)[0].completed)
            self.assertEqual(photo_path(replacement, database).read_bytes(), jpeg)

    def test_registered_photo_marks_the_same_daily_mission_complete(self):
        with patch("app.register_photo", return_value=True) as mark, \
                patch.object(self.controller, "refresh"):
            self.controller._photo_finished(
                self.draw, b"jpeg"
            )

        mark.assert_called_once_with(self.draw, b"jpeg")
        self.assertIn("인증샷이 저장됐어요", self.controller.photoStatus)

    def test_unreadable_photo_does_not_mark_mission_complete(self):
        with patch("app.register_photo") as mark:
            self.controller._photo_finished(
                self.draw, b""
            )

        mark.assert_not_called()
        self.assertIn("이미지를 읽을 수 없어요", self.controller.photoStatus)

    def test_photo_does_not_complete_a_replaced_mission(self):
        with patch("app.register_photo", return_value=False) as mark, \
                patch.object(self.controller, "refresh"):
            self.controller._photo_finished(self.draw, b"jpeg")

        mark.assert_called_once_with(self.draw, b"jpeg")
        self.assertIn("미션이 변경", self.controller.photoStatus)


if __name__ == "__main__":
    unittest.main()
