import base64
import json
from http.server import ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from photo_registration import INVITE_PREFIX, REGISTER_PATH, fingerprint, new_device_token
from sync_storage import SyncStorage
from verification_server import PublicVerificationQuota, VerificationHandler


class PhotoRegistrationTests(unittest.TestCase):
    def test_single_use_retry_restart_and_revocation(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "registration.sqlite3"
            secret = "a" * 43
            invite = INVITE_PREFIX + secret
            device, other = new_device_token(), new_device_token()
            with ThreadingHTTPServer(("127.0.0.1", 0), VerificationHandler) as server:
                server.access_token = "legacy-test-code"
                server.public_quota = PublicVerificationQuota(0)
                server.photo_registration_storage = SyncStorage(path)
                server.photo_registration_storage.prepare_photo_registration()
                server.photo_invites = {fingerprint(secret)}
                worker = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01})
                worker.start()
                try:
                    def request(route, body, token=""):
                        target = f"http://127.0.0.1:{server.server_port}{route}"
                        headers = {"Content-Type": "application/json"}
                        if token:
                            headers["Authorization"] = "Bearer " + token
                        data = json.dumps(body).encode()
                        try:
                            with urlopen(Request(target, data=data, headers=headers), timeout=5) as response:
                                return response.status
                        except HTTPError as error:
                            return error.code

                    self.assertEqual(request(REGISTER_PATH, {"qr": "invalid", "deviceToken": device}), 400)
                    self.assertEqual(request(REGISTER_PATH, {"qr": invite, "deviceToken": device}), 204)
                    server.photo_registration_storage = SyncStorage(path)
                    self.assertEqual(request(REGISTER_PATH, {"qr": invite, "deviceToken": device}), 204)
                    self.assertEqual(request(REGISTER_PATH, {"qr": invite, "deviceToken": other}), 409)
                    photo = {"mission": "테스트", "image": base64.b64encode(b"\xff\xd8\xff\xd9").decode()}
                    with patch("verification_server.judge_photo", return_value={"verdict": "completed"}) as judge:
                        self.assertEqual(request("/verify", photo), 401)
                        self.assertEqual(request("/verify", photo, other), 401)
                        self.assertEqual(request("/verify", photo, device), 200)
                        server.photo_invites = frozenset()
                        self.assertEqual(request("/verify", photo, device), 401)
                        judge.assert_called_once()
                finally:
                    server.shutdown()
                    worker.join()
