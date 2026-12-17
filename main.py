#!/usr/bin/env python3
"""Deny Everything: The Cat on the Keyboard.

Entry runner for the make.fun bounty of the same name. The artwork
lives in ``image.jpg`` next to this file; running the script copies
it byte-for-byte to the output path (``/output/entry.png`` by
default, or ``$OUTPUT_PATH`` when set) after proving it is exactly
the picture the bounty gate wants: the right SHA-256, a real JPEG,
1024x1024 pixels, and no larger than 1 MiB.

Standard library only. No decoding, no re-encoding, no surprises:
the bytes that leave are the bytes that arrived.
"""

import hashlib
import os
import sys

SOURCE_NAME = "image.jpg"
EXPECTED_SHA256 = "6550c5a46c4ea6c0e60e6bf1544f2c32ea25f14baa5517e55415addfa457e9c7"
EXPECTED_WIDTH = 1024
EXPECTED_HEIGHT = 1024
MAX_BYTES = 1_048_576
JPEG_SOI = b"\xff\xd8\xff"

# Start-of-frame markers that carry width and height (baseline,
# extended, progressive and friends; lossless and arithmetic SOFs
# included, DHT/DAC-style markers excluded on purpose).
SOF_MARKERS = frozenset(
    [0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7,
     0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF]
)


def die(message):
    """Print a plain error and stop with a non-zero exit."""
    print(f"error: {message}", file=sys.stderr)
    raise SystemExit(1)


def source_path():
    """Absolute path of the artwork shipped with this entry."""
    here = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(here, SOURCE_NAME)


def output_path():
    """Where the verified copy goes."""
    return os.environ.get("OUTPUT_PATH", "/output/entry.png")


def load_image():
    """Read the artwork, or stop with a clear message."""
    path = source_path()
    try:
        with open(path, "rb") as handle:
            return handle.read()
    except OSError as exc:
        die(f"cannot read {path}: {exc}")


def check_digest(data):
    """Refuse anything that is not the exact approved picture."""
    digest = hashlib.sha256(data).hexdigest()
    if digest != EXPECTED_SHA256:
        die(f"sha256 mismatch: got {digest}, want {EXPECTED_SHA256}")
    return digest


def check_magic(data):
    """Refuse anything that does not open with the JPEG SOI bytes."""
    if data[:3] != JPEG_SOI:
        die("not a JPEG: missing SOI marker")


def check_trailer(data):
    """Refuse a JPEG that does not end with the EOI marker."""
    if data[-2:] != b"\xff\xd9":
        die("not a complete JPEG: missing EOI marker at the end")


def jpeg_dimensions(data):
    """Walk the JPEG marker chain and read width/height from SOF."""
    pos = 2
    while pos + 4 <= len(data):
        if data[pos] != 0xFF:
            die(f"bad marker prefix at offset {pos}")
        marker = data[pos + 1]
        if marker in (0xD8, 0xD9, 0x01) or 0xD0 <= marker <= 0xD7:
            pos += 2
            continue
        size = (data[pos + 2] << 8) | data[pos + 3]
        if size < 2 or pos + 2 + size > len(data):
            die(f"truncated JPEG segment at offset {pos}")
        if marker in SOF_MARKERS:
            segment = data[pos + 4:pos + 2 + size]
            height = (segment[1] << 8) | segment[2]
            width = (segment[3] << 8) | segment[4]
            return width, height
        pos += 2 + size
    die("no SOF marker found in JPEG")


def check_gate(data):
    """Apply the bounty gate: format, size in pixels, size in bytes."""
    check_magic(data)
    check_trailer(data)
    width, height = jpeg_dimensions(data)
    if (width, height) != (EXPECTED_WIDTH, EXPECTED_HEIGHT):
        die(f"dimensions {width}x{height}, want "
            f"{EXPECTED_WIDTH}x{EXPECTED_HEIGHT}")
    if len(data) > MAX_BYTES:
        die(f"image is {len(data)} bytes, over the {MAX_BYTES} byte cap")
    return width, height


def write_output(data, digest):
    """Write the verified bytes, then re-read and prove they landed.

    The output folder is created when it does not exist yet, so the
    script works on a fresh machine as well as in the test sandbox.
    """
    dest = output_path()
    folder = os.path.dirname(dest)
    if folder:
        os.makedirs(folder, exist_ok=True)
    try:
        with open(dest, "wb") as handle:
            handle.write(data)
        with open(dest, "rb") as handle:
            written = handle.read()
    except OSError as exc:
        die(f"cannot write {dest}: {exc}")
    if hashlib.sha256(written).hexdigest() != digest:
        die(f"written file {dest} does not match the verified digest")
    return dest


def main():
    data = load_image()
    digest = check_digest(data)
    width, height = check_gate(data)
    dest = write_output(data, digest)
    print(f"wrote {dest}: {len(data)} bytes, "
          f"{width}x{height} JPEG, sha256 {digest}")


if __name__ == "__main__":
    main()
