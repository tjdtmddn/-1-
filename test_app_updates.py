import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from unittest.mock import patch

from PySide6.QtCore import QCoreApplication, QEventLoop, QTimer

from app_updates import AppRelease, AppUpdater


PAYLOAD = b"Windows update test archive"


class RedirectHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.server.visited.append(self.path)
        redirects = {"/start": "/next", "/next": "/asset", "/unsafe": "/untrusted"}
        if self.path in redirects:
            self.send_response(302)
            self.send_header("Location", redirects[self.path])
            self.end_headers()
        else:
            self.send_response(200)
            self.send_header("Content-Length", str(len(PAYLOAD)))
            self.end_headers()
            self.wfile.write(PAYLOAD)

    def log_message(self, format, *args):
        pass


class DownloadProbe(AppUpdater):
    def _apply_update(self, release):
        self.saved = (self._directory / self._asset_name).read_bytes()
        self._set_state("verified")


class UpdateDownloadTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.application = QCoreApplication.instance() or QCoreApplication([])

    def run_download(self, route, checksum):
        with TemporaryDirectory() as folder, ThreadingHTTPServer(("127.0.0.1", 0), RedirectHandler) as server:
            server.visited = []
            worker = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05})
            worker.start()
            base = f"http://127.0.0.1:{server.server_port}"
            updater = DownloadProbe(False)
            updater._enabled = True
            updater._release = AppRelease("0.1.15", base + route, len(PAYLOAD), checksum)
            loop = QEventLoop()
            deadline = QTimer(loop, singleShot=True)
            deadline.timeout.connect(loop.quit)

            def state_changed():
                if updater.state in {"verified", "download_error"}:
                    loop.quit()

            updater.changed.connect(state_changed)
            try:
                with patch("app_updates.QStandardPaths.writableLocation", return_value=folder), patch(
                    "app_updates.allowed_download_url", side_effect=lambda url: url.toString() in {
                        base + "/next", base + "/asset",
                    },
                ):
                    deadline.start(5000)
                    updater.update()
                    if updater.state not in {"verified", "download_error"}:
                        loop.exec()
                    assert updater.state in {"verified", "download_error"}, "Download did not finish"
                    saved = list(Path(folder).rglob("*.zip"))
                    return updater.state, getattr(updater, "saved", None), server.visited, bool(saved)
            finally:
                updater.changed.disconnect(state_changed)
                server.shutdown()
                worker.join()

    def test_follows_allowed_redirects_and_checks_final_bytes(self):
        result = self.run_download("/start", hashlib.sha256(PAYLOAD).hexdigest())
        self.assertEqual(result, ("verified", PAYLOAD, ["/start", "/next", "/asset"], True))

    def test_stops_at_a_redirect_outside_the_allowlist(self):
        result = self.run_download("/unsafe", hashlib.sha256(PAYLOAD).hexdigest())
        self.assertEqual(result, ("download_error", None, ["/unsafe"], False))

    def test_rejects_incorrect_hash_after_redirects(self):
        result = self.run_download("/start", "0" * 64)
        self.assertEqual(result, ("download_error", None, ["/start", "/next", "/asset"], False))
