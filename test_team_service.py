import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread
import unittest

from PySide6.QtCore import QCoreApplication, QEventLoop, QObject, QRunnable, QThreadPool, Signal

from team_service import TeamService


class _WorkerSignals(QObject):
    finished = Signal(object)


class _RequestWorker(QRunnable):
    def __init__(self, base_url):
        super().__init__()
        self.base_url = base_url
        self.signals = _WorkerSignals()

    def run(self):
        try:
            result = TeamService(self.base_url).request_team(
                "c" * 32,
                {
                    "action": "create",
                    "teamId": "",
                    "month": "2026-12",
                    "value": "산책팀",
                    "memberName": "테스터",
                    "requestId": "a" * 32,
                    "missions": ["산책하기"],
                },
            )
        except Exception as error:
            self.signals.finished.emit(error)
        else:
            self.signals.finished.emit(result)


class TeamServiceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.application = QCoreApplication.instance() or QCoreApplication([])

    def test_create_request_uses_member_identity_and_json_payload(self):
        received = {}

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                received["path"] = self.path
                received["member"] = self.headers.get("X-Team-Member")
                received["payload"] = json.loads(
                    self.rfile.read(int(self.headers["Content-Length"]))
                )
                body = json.dumps({
                    "teams": [{"teamId": "a" * 32, "name": "산책팀"}],
                    "selected": "a" * 32,
                    "name": "산책팀",
                    "inviteCode": "B" * 16,
                    "memberCount": 1,
                    "memberStatuses": [{"name": "테스터", "completed": False, "self": True}],
                    "date": "2026-12-01",
                    "month": "2026-12",
                    "monthTitle": "2026년 12월",
                    "mission": "산책하기",
                    "completed": False,
                    "monthly": [],
                    "completedCount": 0,
                }).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, format, *args):
                pass

        server = HTTPServer(("127.0.0.1", 0), Handler)
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            worker = _RequestWorker(
                f"http://127.0.0.1:{server.server_port}/teams"
            )
            loop = QEventLoop()
            results = []
            worker.signals.finished.connect(
                lambda result: (results.append(result), loop.quit())
            )
            QThreadPool.globalInstance().start(worker)
            loop.exec()
            result = results[0]
            if isinstance(result, Exception):
                raise result
        finally:
            server.shutdown()
            thread.join(timeout=2)
            server.server_close()

        self.assertEqual(received["path"], "/teams")
        self.assertEqual(received["member"], "c" * 32)
        self.assertEqual(received["payload"]["action"], "create")
        self.assertEqual(received["payload"]["memberName"], "테스터")
        self.assertEqual(received["payload"]["missions"], ["산책하기"])
        self.assertEqual(result["inviteCode"], "B" * 16)


if __name__ == "__main__":
    unittest.main()
