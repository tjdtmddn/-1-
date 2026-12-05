"""Photo enrollment protocol shared by the app and verification server."""

from hashlib import sha256
import re
import secrets

REGISTER_PATH = "/verify/register"
INVITE_PREFIX = "daily-mission-photo-v1:"
DEVICE_PREFIX = "dm-photo-v1-"
_SECRET = r"[A-Za-z0-9_-]{43}"


def fingerprint(value):
    return sha256(value.encode("ascii")).hexdigest()


def parse_invite(payload):
    if isinstance(payload, str) and re.fullmatch(re.escape(INVITE_PREFIX) + _SECRET, payload):
        return payload[len(INVITE_PREFIX):]
    return ""


def valid_device_token(token):
    return isinstance(token, str) and re.fullmatch(re.escape(DEVICE_PREFIX) + _SECRET, token) is not None


def new_device_token():
    return DEVICE_PREFIX + secrets.token_urlsafe(32)
