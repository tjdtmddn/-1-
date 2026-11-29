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
        self.controller._pending_verification_draw = self.draw

    def test_confirmed_image_marks_the_same_daily_mission_complete(self):
        with patch("app.load_draw", return_value=self.draw), patch("app.mark_completed") as mark, \
                patch.object(self.controller, "refresh"):
            self.controller._on_image_verification_result(
                True, "책을 읽는 모습이 보입니다.", False
            )

        mark.assert_called_once_with(self.draw)
        self.assertIn("AI 인증 완료", self.controller.verificationMessage)

    def test_unclear_image_does_not_mark_mission_complete(self):
        with patch("app.mark_completed") as mark:
            self.controller._on_image_verification_result(
                False, "시간은 사진으로 확인할 수 없습니다.", False
            )

        mark.assert_not_called()
        self.assertIn("완료되지 않았습니다", self.controller.verificationMessage)

    def test_confirmed_image_does_not_complete_a_replaced_mission(self):
        replacement = DailyDraw(
            self.draw.date, Mission("replacement-mission", "다른 미션", "쉬움")
        )
        with patch("app.load_draw", return_value=replacement), \
                patch("app.mark_completed") as mark:
            self.controller._on_image_verification_result(True, "확인됨", False)

        mark.assert_not_called()
        self.assertIn("미션이 변경", self.controller.verificationMessage)


if __name__ == "__main__":
    unittest.main()
