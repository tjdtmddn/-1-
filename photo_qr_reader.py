"""Decode registration QR codes locally on both supported platforms."""

import base64
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QImageReader, QPainter
from PySide6.QtQml import QJSEngine

from photo_registration import parse_invite

MAX_QR_PIXELS = 32_000_000


def read_invite(path):
    if not 0 < Path(path).stat().st_size <= 20 * 1024 * 1024:
        raise ValueError("Invalid QR image size.")
    reader = QImageReader(path)
    reader.setAutoTransform(True)
    size = reader.size()
    if not size.isValid() or size.width() * size.height() > MAX_QR_PIXELS:
        raise ValueError("Invalid QR image dimensions.")
    if max(size.width(), size.height()) > 1100:
        reader.setScaledSize(size.scaled(1100, 1100, Qt.AspectRatioMode.KeepAspectRatio))
    image = reader.read().convertToFormat(QImage.Format.Format_RGBA8888)
    if image.isNull():
        raise ValueError("Unable to read the QR image.")
    # jsQR thresholds 8x8 blocks. Qt's JS engine rejects out-of-bounds typed array writes.
    width, height = (image.width() + 7) & ~7, (image.height() + 7) & ~7
    if (width, height) != (image.width(), image.height()):
        padded = QImage(width, height, QImage.Format.Format_RGBA8888)
        padded.fill(Qt.GlobalColor.white)
        with QPainter(padded) as painter:
            painter.drawImage(0, 0, image)
        image = padded
    runtime = QJSEngine()
    source = Path(__file__).with_name("jsQR.js").read_text(encoding="utf-8")
    if runtime.evaluate(source, "jsQR.js").isError():
        raise ValueError("Unable to load the QR reader.")
    decode = runtime.evaluate("""
        (function (encoded, width, height) {
            const alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
            const pixels = new Uint8ClampedArray(width * height * 4);
            for (let input = 0, output = 0; input < encoded.length; input += 4) {
                const a = alphabet.indexOf(encoded[input]);
                const b = alphabet.indexOf(encoded[input + 1]);
                const c = alphabet.indexOf(encoded[input + 2]);
                const d = alphabet.indexOf(encoded[input + 3]);
                pixels[output++] = (a << 2) | (b >> 4);
                if (c < 0) break;
                pixels[output++] = ((b & 15) << 4) | (c >> 2);
                if (d < 0) break;
                pixels[output++] = ((c & 3) << 6) | d;
            }
            const qr = jsQR(pixels, width, height);
            return qr ? qr.data : "";
        })
    """)
    encoded = base64.b64encode(image.constBits()).decode("ascii")
    result = decode.call([encoded, image.width(), image.height()])
    return parse_invite(result.toString()) if not result.isError() else ""
