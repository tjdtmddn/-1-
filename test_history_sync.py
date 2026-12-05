import json
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from draw_storage import (
    DailyDraw, apply_history_sync, list_records, mark_completed, prepare_history_sync, replace_draw, save_draw,
)
from missions import Mission
from sync_protocol import parse_snapshot, parse_title_state
from sync_storage import SyncStorage
from title_system import (
    apply_title_sync, delete_title, earned_titles, list_title_definitions, load_selected_title,
    prepare_title_sync, save_selected_title, save_title,
)


class HistorySyncTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name)
        self.pc = self.path / "pc.sqlite3"
        self.mobile = self.path / "mobile.sqlite3"
        self.server = SyncStorage(self.path / "shared.sqlite3")
        self.draw = DailyDraw(date(2026, 12, 1), Mission("basic-01", "물 한 컵 더 마시기", "쉬움"))
        self.alternative = DailyDraw(self.draw.date, Mission("basic-06", "스트레칭 5분 하기", "쉬움"))

    def exchange(self, database, profile="test"):
        sent, payload = prepare_history_sync(profile, database)
        records, bases = parse_snapshot(payload, allow_base=True)
        titles_sent, payload["titleState"] = prepare_title_sync(profile, database)
        titles, title_bases = parse_title_state(payload, allow_base=True)
        answer = self.server.exchange(profile, records, bases, titles, title_bases)
        remote_titles, _ = parse_title_state(answer)
        remote, _ = parse_snapshot(answer)
        apply_title_sync(profile, titles_sent, remote_titles, database)
        return apply_history_sync(profile, sent, remote, database)

    def test_both_devices_agree_on_mission_and_completion(self):
        save_draw(self.draw, self.pc)
        self.exchange(self.pc)
        self.exchange(self.mobile)
        self.assertEqual(list_records(self.mobile), list_records(self.pc))
        self.assertTrue(mark_completed(self.draw, self.mobile))
        self.exchange(self.mobile)
        self.exchange(self.pc)
        self.assertTrue(list_records(self.pc)[0].completed)

    def test_conflicting_draw_is_backed_up_and_profiles_are_isolated(self):
        save_draw(self.draw, self.pc)
        save_draw(self.alternative, self.mobile)
        self.exchange(self.pc)
        _, _, conflict = self.exchange(self.mobile)
        self.assertTrue(conflict)
        self.assertEqual(list_records(self.mobile)[0].draw, self.draw)
        backup = json.loads((self.path / "mobile.sync-conflicts.json").read_text(encoding="utf-8"))
        self.assertEqual(backup[0]["record"]["mission_id"], self.alternative.mission.id)
        self.exchange(self.path / "other.sqlite3", profile="other")
        self.assertEqual(list_records(self.path / "other.sqlite3"), [])

    def test_synced_reroll_and_offline_completion(self):
        save_draw(self.draw, self.pc)
        self.exchange(self.pc)
        self.exchange(self.mobile)
        replace_draw(self.alternative, self.draw.mission.id, self.pc)
        self.exchange(self.pc)
        self.exchange(self.mobile)
        self.assertEqual(list_records(self.mobile)[0].draw, self.alternative)

        sent, payload = prepare_history_sync("test", self.mobile)
        entries, bases = parse_snapshot(payload, allow_base=True)
        remote, _ = parse_snapshot(self.server.exchange("test", entries, bases))
        self.assertTrue(mark_completed(self.alternative, self.mobile))
        _, pending, _ = apply_history_sync("test", sent, remote, self.mobile)
        self.assertTrue(pending)
        self.assertTrue(list_records(self.mobile)[0].completed)
        self.exchange(self.mobile)
        self.exchange(self.pc)
        self.assertTrue(list_records(self.pc)[0].completed)

    def test_custom_title_and_selection_sync_both_ways(self):
        save_draw(self.draw, self.pc)
        self.assertTrue(mark_completed(self.draw, self.pc))
        title = save_title("", "함께한 하루", "한 번 완료", "total", 1, self.pc)
        save_selected_title(title, self.pc)

        self.exchange(self.pc)
        self.exchange(self.mobile)
        self.assertEqual(load_selected_title(self.mobile), title)
        self.assertIn(title, {entry["id"] for entry in earned_titles(
            list_records(self.mobile), list_title_definitions(self.mobile)
        )})

        save_selected_title("completed-1", self.mobile)
        self.exchange(self.mobile)
        self.exchange(self.pc)
        self.assertEqual(load_selected_title(self.pc), "completed-1")
        delete_title(title, self.mobile)
        self.exchange(self.mobile)
        self.exchange(self.pc)
        self.assertNotIn(title, {entry["id"] for entry in list_title_definitions(self.pc)})

    def test_three_day_streak_counts_each_day_once(self):
        for day in range(1, 4):
            personal = DailyDraw(date(2026, 12, day), self.draw.mission)
            team = DailyDraw(personal.date, self.alternative.mission, "team")
            for draw in (personal, team):
                save_draw(draw, self.pc)
                mark_completed(draw, self.pc)
        self.assertIn("streak-3", {entry["id"] for entry in earned_titles(list_records(self.pc))})


if __name__ == "__main__":
    unittest.main()
