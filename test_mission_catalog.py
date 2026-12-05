from contextlib import closing
import os
import sqlite3
import tempfile
import unittest

from mission_catalog import active_missions, delete_mission, list_catalog, save_mission
from missions import TEAM_MISSIONS


class MissionCatalogTests(unittest.TestCase):
    def setUp(self):
        handle, self.db_path = tempfile.mkstemp(suffix=".sqlite3")
        os.close(handle)

    def tearDown(self):
        if os.path.exists(self.db_path):
            os.unlink(self.db_path)

    def test_add_duplicate_update_delete(self):
        mission_id = save_mission("테스트 미션", "쉬움", True, db_path=self.db_path)

        catalog = list_catalog(self.db_path)
        self.assertEqual(len(catalog), 101)
        self.assertTrue(any(entry.mission.id == mission_id for entry in catalog))
        self.assertEqual(len(active_missions(self.db_path)), 51)

        with self.assertRaises(ValueError):
            save_mission("테스트 미션", "보통", True, db_path=self.db_path)

        save_mission("테스트 미션 수정", "보통", False, mission_id, self.db_path)
        updated = next(
            entry for entry in list_catalog(self.db_path)
            if entry.mission.id == mission_id
        )
        self.assertEqual(updated.mission.content, "테스트 미션 수정")
        self.assertEqual(updated.mission.difficulty, "보통")
        self.assertFalse(updated.active)
        self.assertEqual(len(active_missions(self.db_path)), 50)

        delete_mission(mission_id, self.db_path)
        self.assertFalse(any(
            entry.mission.id == mission_id
            for entry in list_catalog(self.db_path)
        ))

    def test_default_team_missions_seed_once_and_are_active(self):
        first_read = list_catalog(self.db_path)
        second_read = list_catalog(self.db_path)

        team_entries = [entry for entry in first_read if entry.mission_type == "team"]
        self.assertEqual(len(TEAM_MISSIONS), 50)
        self.assertEqual(len(team_entries), 50)
        self.assertTrue(all(entry.active for entry in team_entries))
        self.assertEqual(
            {entry.mission.id for entry in team_entries},
            {mission.id for mission in TEAM_MISSIONS},
        )
        self.assertEqual(
            len([entry for entry in second_read if entry.mission_type == "team"]),
            50,
        )

    def test_invalid_input_and_duplicate_spacing(self):
        save_mission("공백 정리 테스트", "어려움", True, db_path=self.db_path)

        with self.assertRaises(ValueError):
            save_mission("공백   정리 테스트", "쉬움", True, db_path=self.db_path)

        with self.assertRaises(ValueError):
            save_mission("", "쉬움", True, db_path=self.db_path)

        with self.assertRaises(ValueError):
            save_mission("유효한 내용", "매우 어려움", True, db_path=self.db_path)

    def test_personal_and_team_missions_are_separate(self):
        team_id = save_mission(
            "팀 미션 테스트",
            "보통",
            db_path=self.db_path,
            mission_type="team",
        )

        self.assertNotIn(
            team_id,
            {mission.id for mission in active_missions(self.db_path)},
        )
        self.assertIn(
            team_id,
            {
                mission.id
                for mission in active_missions(self.db_path, mission_type="team")
            },
        )
        team_entry = next(
            entry for entry in list_catalog(self.db_path)
            if entry.mission.id == team_id
        )
        self.assertEqual(team_entry.mission_type, "team")

        save_mission(
            "팀 미션 테스트 수정",
            "어려움",
            True,
            team_id,
            self.db_path,
            "personal",
        )
        self.assertIn(
            team_id,
            {mission.id for mission in active_missions(self.db_path)},
        )
        self.assertNotIn(
            team_id,
            {
                mission.id
                for mission in active_missions(self.db_path, mission_type="team")
            },
        )

    def test_existing_catalog_migrates_to_personal_scope(self):
        with closing(sqlite3.connect(self.db_path)) as connection, connection:
            connection.execute("""
                CREATE TABLE mission_catalog (
                    position INTEGER PRIMARY KEY,
                    mission_id TEXT UNIQUE NOT NULL,
                    content TEXT NOT NULL,
                    difficulty TEXT NOT NULL,
                    active INTEGER NOT NULL CHECK (active IN (0, 1))
                )
            """)
            connection.execute(
                "INSERT INTO mission_catalog VALUES (1, 'old-custom', '기존 미션', '쉬움', 1)"
            )

        migrated = next(
            entry for entry in list_catalog(self.db_path)
            if entry.mission.id == "old-custom"
        )
        self.assertEqual(migrated.mission_type, "personal")


if __name__ == "__main__":
    unittest.main()
