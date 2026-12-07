import json
from http.server import ThreadingHTTPServer
from pathlib import Path
import tempfile
from threading import Thread
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from sync_storage import SyncStorage
from team_sync_store import SharedTeamStore
from verification_server import VerificationHandler


class OnlineTeamEndpointTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        storage = SyncStorage(Path(self.directory.name) / "shared.sqlite3")
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), VerificationHandler)
        self.server.sync_storage = storage
        self.server.shared_teams = SharedTeamStore(storage)
        self.server.sync_preview = False
        self.thread = Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self.directory.cleanup)
        self.addCleanup(self._stop_server)
        self.base_url = f"http://127.0.0.1:{self.server.server_port}/teams"

    def _stop_server(self):
        self.server.shutdown()
        self.thread.join(timeout=2)
        self.server.server_close()

    def _post(self, member_id, payload):
        request = Request(
            self.base_url,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "X-Team-Member": member_id,
            },
            method="POST",
        )
        try:
            response = urlopen(request, timeout=3)
        except HTTPError as error:
            response = error
        with response:
            return response.status, json.loads(response.read())

    def test_create_and_complete_use_shared_team_store(self):
        member_id = "a" * 32
        status, created = self._post(member_id, {
            "action": "create",
            "teamId": "",
            "month": "2026-12",
            "value": "인터넷 팀",
            "memberName": "테스터",
            "requestId": "b" * 32,
            "missions": ["온라인 미션"],
        })
        self.assertEqual(status, 200)
        self.assertEqual(created["mission"], "온라인 미션")
        self.assertEqual(len(created["inviteCode"]), 16)

        status, completed = self._post(member_id, {
            "action": "complete",
            "teamId": created["selected"],
            "month": "2026-12",
            "date": created["date"],
            "missions": ["온라인 미션"],
        })
        self.assertEqual(status, 200)
        self.assertTrue(completed["completed"])

    def test_rejects_invalid_member_identity(self):
        status, response = self._post("not-a-member", {
            "action": "list",
            "teamId": "",
            "month": "2026-12",
        })
        self.assertEqual(status, 400)
        self.assertEqual(response["error"], "Invalid team member.")


if __name__ == "__main__":
    unittest.main()
