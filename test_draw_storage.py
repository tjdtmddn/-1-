from datetime import date
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from app import MissionController
from draw_storage import (
    DailyDraw,
    list_records,
    load_draw,
    mark_completed,
    replace_draw,
    save_draw,
)
from missions import Mission


class DrawStorageTests(unittest.TestCase):
    def test_replace_draw_resets_completion_and_checks_expected_mission(self):
        with tempfile.TemporaryDirectory() as directory:
            db_path = Path(directory) / "draws.sqlite3"
            day = date(2026, 12, 1)
            personal = DailyDraw(day, Mission("personal", "개인 미션", "쉬움"))
            original = DailyDraw(
                day, Mission("original", "기존 팀 미션", "쉬움"), "team"
            )
            replacement = DailyDraw(
                day, Mission("replacement", "새 미션", "어려움"), "team"
            )
            save_draw(personal, db_path)
            save_draw(original, db_path)
            mark_completed(original, db_path)

            replace_draw(replacement, "original", db_path)
            records = {
                record.draw.mission_type: record for record in list_records(db_path)
            }
            self.assertEqual(records["team"].draw.mission.id, "replacement")
            self.assertEqual(records["team"].draw.mission.difficulty, "어려움")
            self.assertFalse(records["team"].completed)
            self.assertEqual(records["personal"].draw.mission.id, "personal")
            self.assertFalse(records["personal"].completed)

            with self.assertRaises(ValueError):
                replace_draw(original, "original", db_path)

    def test_personal_and_team_draws_are_independent_on_same_day(self):
        with tempfile.TemporaryDirectory() as directory:
            db_path = Path(directory) / "draws.sqlite3"
            day = date(2026, 12, 1)
            personal = DailyDraw(day, Mission("personal", "개인 미션", "쉬움"))
            team = DailyDraw(day, Mission("team", "팀 미션", "보통"), "team")

            save_draw(personal, db_path)
            save_draw(team, db_path)
            mark_completed(personal, db_path)

            records = {
                record.draw.mission_type: record for record in list_records(db_path)
            }
            self.assertEqual(set(records), {"personal", "team"})
            self.assertTrue(records["personal"].completed)
            self.assertFalse(records["team"].completed)
            self.assertEqual(load_draw(day, db_path, "team"), team)

            replacement = DailyDraw(
                day, Mission("replacement-team", "바뀐 팀 미션", "어려움"), "team"
            )
            replace_draw(replacement, "team", db_path)
            records = {
                record.draw.mission_type: record for record in list_records(db_path)
            }
            self.assertTrue(records["personal"].completed)
            self.assertEqual(records["team"].draw, replacement)
            self.assertFalse(records["team"].completed)

    def test_legacy_flat_history_migrates_to_personal_and_preserves_old_data(self):
        with tempfile.TemporaryDirectory() as directory:
            db_path = Path(directory) / "draws.sqlite3"
            history_path = db_path.with_suffix(".json")
            day = date(2026, 12, 1)
            history_path.write_text(json.dumps({
                day.isoformat(): {
                    "mission_id": "old-personal",
                    "mission": "기존 개인 미션",
                    "difficulty": "쉬움",
                    "completed": True,
                },
            }), encoding="utf-8")

            personal = load_draw(day, db_path)
            self.assertEqual(personal.mission.id, "old-personal")
            team = DailyDraw(day, Mission("new-team", "새 팀 미션", "보통"), "team")
            save_draw(team, db_path)

            records = {
                record.draw.mission_type: record for record in list_records(db_path)
            }
            self.assertTrue(records["personal"].completed)
            self.assertEqual(records["personal"].draw.mission.id, "old-personal")
            self.assertEqual(records["team"].draw, team)

    def test_controller_reroll_requires_admin_and_uses_selected_difficulty(self):
        with patch.object(MissionController, "refresh"):
            controller = MissionController()
        current_day = date.today()
        current = Mission("current", "현재 미션", "보통")
        alternative = Mission("alternative", "대체 미션", "어려움")
        controller._today = current_day
        controller._daily = {
            "missionId": current.id,
            "difficulty": current.difficulty,
            "missionType": "team",
        }
        controller._mission_type = "team"

        with patch("app.replace_draw") as replace:
            controller.rerollToday("어려움")
            self.assertIn("관리자", controller.error)
            replace.assert_not_called()

            controller._admin_unlocked = True
            same_difficulty = Mission("same-difficulty", "같은 난이도", "보통")
            with patch("app.active_missions", return_value=[
                current, same_difficulty, alternative,
            ]), \
                    patch.object(controller, "refresh"):
                controller.rerollToday("어려움")

        replace.assert_called_once_with(
            DailyDraw(current_day, alternative, "team"),
            current.id,
        )

    def test_controller_draws_from_selected_team_pool(self):
        with patch.object(MissionController, "refresh"):
            controller = MissionController()
        controller._today = date.today()
        controller.setMissionType("team")
        team_mission = Mission("team-mission", "함께하는 미션", "쉬움")

        with patch("app.active_missions", return_value=[team_mission]) as active, \
                patch("app.save_draw") as save, \
                patch.object(controller, "refresh"):
            controller.pick("쉬움")

        active.assert_called_once_with(mission_type="team")
        save.assert_called_once_with(
            DailyDraw(date.today(), team_mission, "team")
        )

    def test_controller_can_switch_modes_after_drawing_one(self):
        with patch.object(MissionController, "refresh"):
            controller = MissionController()
        controller._catalog = [
            {"active": True, "difficulty": "쉬움", "missionType": "personal"},
            {"active": True, "difficulty": "어려움", "missionType": "team"},
        ]

        controller.setMissionType("team")
        self.assertEqual(controller.missionType, "team")
        self.assertEqual(controller.availableDifficulties, ["어려움"])

        team_record = {"missionId": "team-mission", "missionType": "team"}
        personal_record = {"missionId": "personal-mission", "missionType": "personal"}
        controller._today_draws = {"team": team_record, "personal": personal_record}
        controller._daily = team_record
        controller.setMissionType("personal")
        self.assertEqual(controller.missionType, "personal")
        self.assertEqual(controller.daily["missionId"], "personal-mission")
        controller.setMissionType("team")
        self.assertEqual(controller.daily["missionId"], "team-mission")

    def test_controller_rejects_unavailable_reroll_difficulty(self):
        with patch.object(MissionController, "refresh"):
            controller = MissionController()
        controller._admin_unlocked = True
        controller._today = date.today()
        controller._daily = {"missionId": "current", "difficulty": "보통"}

        with patch("app.active_missions", return_value=[]), \
                patch("app.replace_draw") as replace:
            controller.rerollToday("어려움")

        self.assertIn("활성 미션이 없습니다", controller.error)
        replace.assert_not_called()


if __name__ == "__main__":
    unittest.main()
