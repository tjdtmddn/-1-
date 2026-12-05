"""Create a single-use photo registration QR and print its server fingerprint."""

import argparse
from pathlib import Path
import secrets

from photo_registration import INVITE_PREFIX, fingerprint


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="New PNG file, outside the project repository")
    output = parser.parse_args().output
    if output.suffix.lower() != ".png" or output.exists():
        parser.error("Provide a new PNG file.")
    if output.resolve().is_relative_to(Path(__file__).resolve().parent):
        parser.error("Save the QR outside the project repository.")
    try:
        import qrcode
    except ImportError:
        parser.error("Install the QR generator with python -m pip install 'qrcode[pil]'.")
    secret = secrets.token_urlsafe(32)
    image = qrcode.make(INVITE_PREFIX + secret)
    with output.open("xb") as target:
        image.save(target, format="PNG")
    print("Add this fingerprint to DAILY_MISSION_PHOTO_INVITES on the server:")
    print(fingerprint(secret))


if __name__ == "__main__":
    main()
