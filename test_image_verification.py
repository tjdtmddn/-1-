import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from image_verification import (
    OPENAI_API_KEY_ENV,
    ImageVerificationError,
    verify_mission_image,
)


class ImageVerificationTests(unittest.TestCase):
    def setUp(self):
        handle, path = tempfile.mkstemp(suffix=".jpg")
        os.close(handle)
        self.image_path = Path(path)
        self.image_path.write_bytes(b"test-image")

    def tearDown(self):
        self.image_path.unlink(missing_ok=True)

    @staticmethod
    def response(status, reason):
        return {
            "output": [
                {
                    "type": "message",
                    "content": [
                        {
                            "type": "output_text",
                            "text": json.dumps({"status": status, "reason": reason}),
                        }
                    ],
                }
            ]
        }

    def test_complete_judgment_sends_image_and_mission(self):
        class FakeResponse:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self):
                return json.dumps(
                    self.response_data
                ).encode("utf-8")

        fake_response = FakeResponse()
        fake_response.response_data = self.response("complete", "책을 읽는 모습이 보입니다.")

        with patch.dict(os.environ, {OPENAI_API_KEY_ENV: "test-key"}):
            with patch("image_verification.urllib.request.urlopen", return_value=fake_response) as open_url:
                complete, reason = verify_mission_image(self.image_path, "책 10쪽 읽기")

        request = open_url.call_args.args[0]
        payload = json.loads(request.data.decode("utf-8"))
        self.assertEqual(request.get_header("Authorization"), "Bearer test-key")
        self.assertFalse(payload["store"])
        self.assertIn("책 10쪽 읽기", payload["input"][0]["content"][0]["text"])
        self.assertTrue(payload["input"][0]["content"][1]["image_url"].startswith("data:image/jpeg;base64,"))
        self.assertTrue(complete)
        self.assertEqual(reason, "책을 읽는 모습이 보입니다.")

    def test_unclear_judgment_does_not_complete(self):
        class FakeResponse:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self):
                return json.dumps(
                    self.response_data
                ).encode("utf-8")

        fake_response = FakeResponse()
        fake_response.response_data = self.response("unclear", "시간 조건은 사진으로 확인할 수 없습니다.")

        with patch.dict(os.environ, {OPENAI_API_KEY_ENV: "test-key"}):
            with patch("image_verification.urllib.request.urlopen", return_value=fake_response):
                complete, reason = verify_mission_image(self.image_path, "10분 산책하기")

        self.assertFalse(complete)
        self.assertIn("사진으로 확인할 수 없습니다", reason)

    def test_rejects_unsupported_image_before_api_call(self):
        with patch.dict(os.environ, {OPENAI_API_KEY_ENV: "test-key"}):
            with patch("image_verification.urllib.request.urlopen") as open_url:
                with self.assertRaises(ImageVerificationError):
                    verify_mission_image(self.image_path.with_suffix(".bmp"), "미션")

        open_url.assert_not_called()

    def test_requires_api_key_without_sending_request(self):
        with patch.dict(os.environ, {OPENAI_API_KEY_ENV: ""}):
            with patch("image_verification.urllib.request.urlopen") as open_url:
                with self.assertRaises(ImageVerificationError):
                    verify_mission_image(self.image_path, "미션")

        open_url.assert_not_called()


if __name__ == "__main__":
    unittest.main()
