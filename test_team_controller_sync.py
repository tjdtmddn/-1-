import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from team_controller import _perform_cloud_action
from team_missions import TeamMissionStore


class TeamControllerCloudTests(unittest.TestCase):
    def test_refresh_migrates_local_history_with_legacy_invite(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "teams.json"
            missions = ("산책하기", "책 읽기")
            store = TeamMissionStore(path, missions)
            team_id = store.create_team("기존 팀")
            historic_day = date.today() - timedelta(days=1)
            store.get_daily_mission(team_id, historic_day)
            store.complete(team_id, historic_day)
            local_record = store.records[historic_day.isoformat()][team_id]
            local_invite = store.teams[team_id]["invite_code"]
            state = {
                "teams": [{"teamId": team_id, "name": "기존 팀"}],
                "selected": team_id,
                "month": date.today().strftime("%Y-%m"),
                "monthTitle": "이번 달",
                "date": date.today().isoformat(),
                "mission": "",
                "completed": False,
                "memberCount": 1,
                "memberStatuses": [],
                "monthly": [],
                "completedCount": 0,
            }

            with patch("team_controller.TeamService") as service_class:
                service = service_class.return_value
                service.request_team.side_effect = [
                    {**state, "teams": [], "selected": ""},
                    {"ok": True},
                    state,
                ]
                result, selected = _perform_cloud_action(
                    path,
                    missions,
                    uuid4().hex,
                    "refresh",
                    "",
                    "",
                    "",
                    date.today().strftime("%Y-%m"),
                    date.today().isoformat(),
                    "",
                )

            self.assertEqual(selected, team_id)
            self.assertEqual(result["teams"], state["teams"])
            self.assertEqual(service.request_team.call_count, 3)
            migration = service.request_team.call_args_list[1].args[1]
            self.assertEqual(migration["action"], "migrate")
            self.assertEqual(migration["teamId"], team_id)
            self.assertEqual(migration["legacyInvite"], local_invite)
            self.assertEqual(
                migration["records"],
                [{"date": historic_day.isoformat(), **local_record}],
            )

    def test_refresh_does_not_repeat_migration_when_team_is_online(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "teams.json"
            missions = ("산책하기",)
            store = TeamMissionStore(path, missions)
            team_id = store.create_team("이미 이전된 팀")
            state = {
                "teams": [{"teamId": team_id, "name": "이미 이전된 팀"}],
                "selected": team_id,
                "month": date.today().strftime("%Y-%m"),
                "monthTitle": "이번 달",
                "date": date.today().isoformat(),
                "mission": "산책하기",
                "completed": False,
                "memberCount": 1,
                "memberStatuses": [],
                "monthly": [],
                "completedCount": 0,
            }
            with patch("team_controller.TeamService") as service_class:
                service_class.return_value.request_team.return_value = state
                result, selected = _perform_cloud_action(
                    path,
                    missions,
                    uuid4().hex,
                    "refresh",
                    "",
                    "",
                    team_id,
                    date.today().strftime("%Y-%m"),
                    date.today().isoformat(),
                    "",
                )

            self.assertEqual(selected, team_id)
            self.assertEqual(result, state)
            service_class.return_value.request_team.assert_called_once()


if __name__ == "__main__":
    unittest.main()
