from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from draw_storage import DailyDraw, list_records, save_draw
from mission_catalog import (
    active_missions, apply_catalog_sync, delete_mission, prepare_catalog_sync, save_mission,
)
from missions import MISSIONS
from sync_protocol import parse_catalog
from sync_storage import SyncStorage
from team_sync_store import SharedTeamStore, TeamActionError


class CatalogTeamSyncTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        self.pc = root / "pc.sqlite3"
        self.phone = root / "phone.sqlite3"
        self.storage = SyncStorage(root / "shared.sqlite3")
        self.today = date(2026, 12, 1)

    def catalog_sync(self, path, profile="owner"):
        sent, payload = prepare_catalog_sync(profile, path)
        entries, bases = parse_catalog({"catalog": payload}, allow_base=True)
        answer = self.storage.exchange(profile, {}, {}, catalog=entries, catalog_bases=bases)
        remote, _ = parse_catalog(answer)
        apply_catalog_sync(profile, sent, remote, path)
        return remote

    def test_catalog_merges_independent_edits_and_preserves_history_on_delete(self):
        draw = DailyDraw(self.today, MISSIONS[0])
        save_draw(draw, self.pc)
        self.catalog_sync(self.pc)
        self.catalog_sync(self.phone)
        save_mission(draw.mission.content, "어려움", False, draw.mission.id, self.pc)
        new_id = save_mission("새로운 개인 미션", "보통", db_path=self.phone)
        self.catalog_sync(self.pc)
        self.catalog_sync(self.phone)
        merged = self.catalog_sync(self.pc)
        self.assertFalse(merged[draw.mission.id]["active"])
        self.assertEqual(merged[draw.mission.id]["difficulty"], "어려움")
        self.assertIn(new_id, merged)
        self.assertNotIn(draw.mission.id, {mission.id for mission in active_missions(self.phone)})

        delete_mission(draw.mission.id, self.pc)
        self.catalog_sync(self.pc)
        merged = self.catalog_sync(self.phone)
        self.assertNotIn(draw.mission.id, merged)
        self.assertEqual(list_records(self.pc)[0].draw, draw)
        self.assertIn(draw.mission.id, self.catalog_sync(self.phone.parent / "other.sqlite3", "other"))

    def test_first_catalog_deletion_survives_a_new_device_with_defaults(self):
        delete_mission(MISSIONS[0].id, self.pc)
        self.catalog_sync(self.pc)
        self.assertNotIn(MISSIONS[0].id, self.catalog_sync(self.phone))

    def test_team_join_and_completion_are_member_specific(self):
        initial, _ = prepare_catalog_sync("owner", self.pc)
        for mission_id, entry in initial.items():
            if entry["missionType"] == "team":
                delete_mission(mission_id, self.pc)
        save_mission("함께한 순간 정리하기", "쉬움", db_path=self.pc, mission_type="team")
        self.catalog_sync(self.pc)
        teams = SharedTeamStore(self.storage)
        create = {"action": "create", "value": "함께하는 팀", "memberName": "팀장", "requestId": "a" * 32}
        created = teams.perform("owner", create, today=self.today)
        team_id = created["selected"]
        self.assertEqual(created["mission"], "함께한 순간 정리하기")
        self.assertEqual(teams.perform("owner", create, today=self.today)["memberCount"], 1)
        join = {"action": "join", "value": created["inviteCode"].lower(), "memberName": "팀원"}
        self.assertEqual(teams.perform("guest", join, today=self.today)["memberCount"], 2)
        self.assertEqual(teams.perform("guest", join, today=self.today)["memberCount"], 2)
        with self.assertRaises(TeamActionError):
            teams.perform("outsider", {"action": "list", "teamId": team_id}, today=self.today)

        finish = {"action": "complete", "teamId": team_id, "date": self.today.isoformat()}
        with self.assertRaises(TeamActionError):
            teams.perform("outsider", finish, today=self.today)
        own_state = teams.perform("guest", finish, today=self.today)
        owner_state = teams.perform("owner", {"action": "list", "teamId": team_id}, today=self.today)
        self.assertTrue(own_state["completed"])
        self.assertFalse(owner_state["completed"])
        self.assertEqual(owner_state["mission"], own_state["mission"])
        self.assertEqual({item["name"]: item["completed"] for item in owner_state["memberStatuses"]},
                         {"팀장": False, "팀원": True})

    def test_cloud_team_migration_preserves_history_and_allows_copied_local_data(self):
        teams = SharedTeamStore(self.storage)
        team_id = "a" * 32
        today = date(2026, 12, 15)
        historic_day = date(2026, 12, 2).isoformat()
        record = {
            "date": historic_day,
            "mission": "기존 산책 미션",
            "completed": True,
        }
        migration = {
            "action": "migrate",
            "teamId": team_id,
            "month": self.today.strftime("%Y-%m"),
            "value": "기존 팀",
            "memberName": "이전 기기 A",
            "legacyInvite": "A1B2C3D4",
            "missions": ["온라인 사용자 미션"],
            "records": [record],
        }

        first = teams.perform("device-a", migration, today=today)
        self.assertEqual(first["selected"], team_id)
        self.assertEqual(first["mission"], "온라인 사용자 미션")
        self.assertEqual(first["inviteCode"] and len(first["inviteCode"]), 16)
        self.assertEqual(first["memberCount"], 1)

        second = teams.perform(
            "device-b",
            {**migration, "memberName": "이전 기기 B"},
            today=today,
        )
        self.assertEqual(second["memberCount"], 2)
        history = next(item for item in second["monthly"] if item["date"] == historic_day)
        self.assertTrue(history["completed"])

        repeated = teams.perform("device-a", migration, today=today)
        self.assertEqual(repeated["memberCount"], 2)
        self.assertEqual(repeated["inviteCode"], first["inviteCode"])


if __name__ == "__main__":
    unittest.main()
