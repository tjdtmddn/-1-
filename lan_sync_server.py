"""TLS host for a local Daily Mission group."""
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import hmac
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import secrets
import sqlite3
import ssl
from tempfile import NamedTemporaryFile
from threading import BoundedSemaphore, Thread

from asn1crypto import keys, pem, x509
from ecdsa import NIST256p, SigningKey
from ecdsa.util import sigencode_der

from sync_protocol import (
    MAX_SYNC_BYTES, SYNC_PATH, TEAM_PATH, encode, parse_catalog, parse_snapshot, parse_title_state, valid_code,
)
from sync_storage import SyncStorage
from team_sync_store import SharedTeamStore, TeamActionError


PORT = 8877
PEER_NAME = "daily-mission-sync.invalid"


def _certificate_time(value):
    return x509.Time({"utc_time" if value.year < 2050 else "general_time": value})


def _create_identity():
    key = SigningKey.generate(curve=NIST256p, hashfunc=sha256)
    name = x509.Name.build({"common_name": PEER_NAME})
    now = datetime.now(timezone.utc)
    algorithm = {"algorithm": "sha256_ecdsa"}
    signed_fields = x509.TbsCertificate({
        "version": "v3",
        "serial_number": secrets.randbits(159) or 1,
        "signature": algorithm,
        "issuer": name,
        "validity": {
            "not_before": _certificate_time(now - timedelta(days=1)),
            "not_after": _certificate_time(now + timedelta(days=3650)),
        },
        "subject": name,
        "subject_public_key_info": keys.PublicKeyInfo.load(key.verifying_key.to_der()),
        "extensions": [{
            "extn_id": "subject_alt_name",
            "extn_value": [x509.GeneralName(name="dns_name", value=PEER_NAME)],
        }],
    })
    certificate = x509.Certificate({
        "tbs_certificate": signed_fields,
        "signature_algorithm": algorithm,
        "signature_value": key.sign_deterministic(signed_fields.dump(), sigencode=sigencode_der),
    })
    return pem.armor("CERTIFICATE", certificate.dump()) + key.to_pem(format="pkcs8")


def _identity(directory):
    directory.mkdir(parents=True, exist_ok=True)
    identity = directory / "identity.pem"
    if not identity.exists():
        certificate_and_key = _create_identity()
        try:
            with identity.open("xb") as target:
                target.write(certificate_and_key)
        except FileExistsError:
            pass
    kind, _, certificate = pem.unarmor(identity.read_bytes())
    if kind != "CERTIFICATE":
        raise ValueError("Invalid local TLS certificate.")
    fingerprint = sha256(certificate).hexdigest()
    code_file = directory / "pairing-code"
    if not code_file.exists():
        try:
            with code_file.open("x", encoding="ascii") as target:
                target.write(secrets.token_urlsafe(24))
        except FileExistsError:
            pass
    code = code_file.read_text(encoding="ascii")
    if not valid_code(code):
        raise ValueError("Invalid local pairing code.")
    return identity, fingerprint, code


class _Handler(BaseHTTPRequestHandler):
    def setup(self):
        self.request.settimeout(8)
        super().setup()

    def log_message(self, format, *args):
        pass

    def do_POST(self):
        if self.path not in (SYNC_PATH, TEAM_PATH):
            self._reply(404, {"error": "Not found."})
            return
        supplied = self.headers.get("Authorization", "").encode("utf-8")
        profile = next((profile for auth, profile in self.server.profiles.items()
                        if hmac.compare_digest(supplied, auth)), None)
        if profile is None:
            self._reply(401, {"error": "Invalid pairing code."})
            return
        team = self.path == TEAM_PATH
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= (4096 if team else MAX_SYNC_BYTES):
                raise ValueError("Invalid request size.")
            payload = json.loads(self.rfile.read(length))
            if not isinstance(payload, dict):
                raise ValueError("Invalid request.")
            if team:
                result = self.server.teams.perform(profile, payload)
            else:
                records, bases = parse_snapshot(payload, allow_base=True)
                titles, title_bases = parse_title_state(payload, allow_base=True)
                catalog, catalog_bases = parse_catalog(payload, allow_base=True)
                result = self.server.storage.exchange(profile, records, bases, titles, title_bases,
                                                      catalog, catalog_bases)
        except TeamActionError as error:
            self._reply(400, {"error": str(error)})
        except (ValueError, RecursionError):
            self._reply(400, {"error": "Invalid sync request."})
        except (OSError, sqlite3.Error):
            self._reply(503, {"error": "Storage unavailable."})
        else:
            self._reply(200, result)

    def _reply(self, status, payload):
        raw = encode(payload)
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


class _Server(ThreadingHTTPServer):
    def get_request(self):
        socket, address = super().get_request()
        try:
            return self.context.wrap_socket(socket, server_side=True, do_handshake_on_connect=False), address
        except (OSError, ValueError) as error:
            socket.close()
            raise OSError("TLS socket setup failed.") from error

    def process_request(self, request, address):
        if self.slots.acquire(blocking=False):
            try:
                super().process_request(request, address)
            except Exception:
                self.slots.release()
                raise
        else:
            self.shutdown_request(request)

    def process_request_thread(self, request, address):
        try:
            super().process_request_thread(request, address)
        finally:
            self.slots.release()


class LanSyncHost:
    def __init__(self, address, directory, port=PORT):
        directory = Path(directory)
        identity, fingerprint, code = _identity(directory)
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        context.load_cert_chain(str(identity))
        storage = SyncStorage(directory / "shared.sqlite3")
        teams = SharedTeamStore(storage)
        self._members_file = directory / "members.json"
        self._members = json.loads(self._members_file.read_text(encoding="ascii")) if self._members_file.exists() else []
        if not isinstance(self._members, list) or any(not valid_code(member) for member in self._members):
            raise ValueError("Invalid local team pairing data.")
        self._owner_code = code
        self.server = _Server((address, port), _Handler, bind_and_activate=False)
        try:
            self.server.context = context
            self._update_profiles()
            self.server.storage = storage
            self.server.teams = teams
            self.server.slots = BoundedSemaphore(8)
            self.server.server_bind()
            self.server.server_activate()
        except OSError:
            self.server.server_close()
            raise
        self._prefix = f"DM1:{address}:{self.server.server_port}:{fingerprint}:"
        self.pairing = self._prefix + code
        self.thread = Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.1}, daemon=True)
        self.thread.start()

    def _update_profiles(self):
        self.server.profiles = {
            ("Bearer " + code).encode("ascii"): sha256(code.encode("ascii")).hexdigest()
            for code in (self._owner_code, *self._members)
        }

    def create_member_pairing(self):
        if len(self._members) >= 16:
            raise ValueError("Too many team pairings.")
        code = secrets.token_urlsafe(24)
        members = [*self._members, code]
        with NamedTemporaryFile(mode="w", encoding="ascii", dir=self._members_file.parent, delete=False) as file:
            temporary = Path(file.name)
            json.dump(members, file)
        try:
            temporary.replace(self._members_file)
        finally:
            temporary.unlink(missing_ok=True)
        self._members = members
        self._update_profiles()
        return self._prefix + code

    def close(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
