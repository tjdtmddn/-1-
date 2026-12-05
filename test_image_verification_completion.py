import unittest
from datetime import date
from unittest.mock import patch

from app import MissionController
from draw_storage import DailyDraw
from missions import Mission


class ImageVerificationCompletionTests(unittest.TestCase):
    def setUp(self):
        with patch("app.list_records", return_value=[]), patch("app.list_catalog", return_value=[]):
            self.controller = MissionController()
        self.draw = DailyDraw(date.today(), Mission("test-mission", "책 10쪽 읽기", "쉬움"))
        self.controller._today = self.draw.date
        self.controller._daily = {"completed": False}

    def test_confirmed_image_marks_the_same_daily_mission_complete(self):
        with patch("app.mark_completed", return_value=True) as mark, \
                patch.object(self.controller, "refresh"):
            self.controller._photo_finished(
                self.draw, "completed", "책을 읽는 모습이 보입니다."
            )

        mark.assert_called_once_with(self.draw)
        self.assertIn("책을 읽는 모습", self.controller.photoStatus)

    def test_unclear_image_does_not_mark_mission_complete(self):
        with patch("app.mark_completed") as mark:
            self.controller._photo_finished(
                self.draw, "uncertain", "시간은 사진으로 확인할 수 없습니다."
            )

        mark.assert_not_called()
        self.assertIn("시간은 사진으로 확인할 수 없습니다", self.controller.photoStatus)

    def test_confirmed_image_does_not_complete_a_replaced_mission(self):
        with patch("app.mark_completed", return_value=False) as mark, \
                patch.object(self.controller, "refresh"):
            self.controller._photo_finished(self.draw, "completed", "확인됨")

        mark.assert_called_once_with(self.draw)
        self.assertIn("미션이 변경", self.controller.photoStatus)


if __name__ == "__main__":
    unittest.main()
