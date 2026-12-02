import json
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

from missions import TEAM_MISSIONS
from team_controller import TeamController
from team_missions import TeamMissionStore


class TeamMissionStoreTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.path = Path(self.temp_dir.name) / "teams.json"
        self.store = TeamMissionStore(self.path, ("첫 번째 미션", "두 번째 미션"))

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_invite_code_joins_team_and_persists_member_count(self):
        team_id = self.store.create_team("산책팀")
        invite_code = self.store.teams[team_id]["invite_code"]

        joined_team_id = self.store.join_team(invite_code.lower())
        self.assertEqual(joined_team_id, team_id)
        self.assertEqual(self.store.teams[team_id]["member_count"], 2)

        with self.assertRaises(ValueError):
            self.store.join_team("INVALID")
        self.assertEqual(self.store.teams[team_id]["member_count"], 2)

        loaded_store = TeamMissionStore(
            self.path, ("첫 번째 미션", "두 번째 미션")
        )
        self.assertEqual(loaded_store.teams[team_id]["member_count"], 2)
        self.assertEqual(loaded_store.teams[team_id]["invite_code"], invite_code)

    def test_team_history_keeps_mission_and_completion_by_date(self):
        team_id = self.store.create_team("독서팀")
        first_day = date(2026, 11, 29)
        second_day = date(2026, 11, 30)
        first_mission = self.store.get_daily_mission(team_id, first_day)["mission"]
        self.store.complete(team_id, first_day)
        second_mission = self.store.get_daily_mission(team_id, second_day)["mission"]

        loaded_store = TeamMissionStore(
            self.path, ("첫 번째 미션", "두 번째 미션")
        )
        history = loaded_store.get_team_history(team_id)
        self.assertEqual([entry[0] for entry in history], [second_day, first_day])
        self.assertEqual(history[0][1], {"mission": second_mission, "completed": False})
        self.assertEqual(history[1][1], {"mission": first_mission, "completed": True})

    def test_legacy_named_members_are_migrated_to_invite_team(self):
        team_id = "legacy-team"
        legacy_data = {
            "teams": {
                team_id: {"name": "기존 팀", "members": ["민수", "지우"]}
            },
            "records": {},
        }
        self.path.write_text(
            json.dumps(legacy_data, ensure_ascii=False), encoding="utf-8"
        )

        loaded_store = TeamMissionStore(
            self.path, ("첫 번째 미션", "두 번째 미션")
        )
        team = loaded_store.teams[team_id]
        self.assertEqual(team["member_count"], 2)
        self.assertEqual(len(team["invite_code"]), 8)
        self.assertNotIn("members", team)
        self.assertEqual(loaded_store.join_team(team["invite_code"]), team_id)

    def test_controller_uses_active_team_catalog_for_group_draws(self):
        controller = TeamController()
        controller._path = self.path
        expected = TEAM_MISSIONS[0]

        with patch("team_controller.active_missions", return_value=[expected]):
            with controller._open() as store:
                self.assertEqual(store.missions, (expected.content,))


if __name__ == "__main__":
    unittest.main()
