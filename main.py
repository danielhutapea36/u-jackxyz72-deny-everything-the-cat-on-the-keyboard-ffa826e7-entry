#!/usr/bin/env python3
"""Deny Everything: The Cat on the Keyboard.

Entry program for the make.fun image bounty. It copies ``image.jpg``
byte-identically to ``/output/entry.png`` after verifying the gate:

- the file is a whole JPEG (SOI magic, EOI marker at the end),
- it is exactly 1024x1024 (dimensions read from the SOF marker),
- it is at most 1 MiB,
- its SHA-256 matches the verified source bytes.

After writing, the output is read back and its hash is checked again
against the source, so the file on disk is proven identical.

Standard library only. No network, no clock, no randomness.
"""

import hashlib
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SOURCE = os.path.join(HERE, "image.jpg")
OUTPUT = "/output/entry.png"

MAX_BYTES = 1_048_576
EXPECT_WIDTH = 1024
EXPECT_HEIGHT = 1024
EXPECT_SHA256 = "6550c5a46c4ea6c0e60e6bf1544f2c32ea25f14baa5517e55415addfa457e9c7"

JPEG_SOI = b"\xff\xd8"
JPEG_EOI = b"\xff\xd9"


def sha256_hex(data):
    return hashlib.sha256(data).hexdigest()


def sof_dimensions(payload):
    """Return (width, height) from one SOF segment payload, or None.

    Payload layout: precision (1 byte), height (2, big-endian),
    width (2, big-endian), then one 3-byte component spec each.
    """
    if len(payload) < 5:
        return None
    height = (payload[1] << 8) | payload[2]
    width = (payload[3] << 8) | payload[4]
    return (width, height)


def jpeg_dimensions(data):
    """Return (width, height) from the first SOF marker, or None.

    Walks the JPEG marker segments. Markers without a length field
    (standalone markers such as RSTn, SOI, EOI, TEM) are skipped with
    no payload. The scan stops at SOS: dimensions live before it.
    """
    if len(data) < 4 or data[:2] != JPEG_SOI:
        return None
    pos = 2
    while pos + 4 <= len(data):
        if data[pos] != 0xFF:
            return None
        marker = data[pos + 1]
        if marker == 0xD9:  # EOI
            return None
        if marker == 0xDA:  # SOS: scan data follows, no dimensions after
            return None
        if marker == 0x01 or 0xD0 <= marker <= 0xD7:
            pos += 2
            continue
        seg_len = (data[pos + 2] << 8) | data[pos + 3]
        if seg_len < 2 or pos + 2 + seg_len > len(data):
            return None
        if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7,
                      0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
            return sof_dimensions(data[pos + 4:pos + 2 + seg_len])
        pos += 2 + seg_len
    return None


def check_source(data):
    """Validate the source bytes against the gate. Raises on failure."""
    if len(data) > MAX_BYTES:
        raise SystemExit(
            "gate: image is %d bytes, over the 1 MiB cap" % len(data))
    if len(data) < 4 or data[:2] != JPEG_SOI:
        raise SystemExit("gate: not a JPEG (missing SOI magic)")
    if not data.endswith(JPEG_EOI):
        raise SystemExit("gate: not a whole JPEG (missing EOI marker)")
    if sha256_hex(data) != EXPECT_SHA256:
        raise SystemExit("gate: source bytes do not match the verified hash")
    dims = jpeg_dimensions(data)
    if dims is None:
        raise SystemExit("gate: no SOF marker found, cannot read dimensions")
    width, height = dims
    if (width, height) != (EXPECT_WIDTH, EXPECT_HEIGHT):
        raise SystemExit(
            "gate: dimensions are %dx%d, need %dx%d"
            % (width, height, EXPECT_WIDTH, EXPECT_HEIGHT))
    return dims


def main():
    with open(SOURCE, "rb") as fh:
        data = fh.read()
    check_source(data)
    os.makedirs(os.path.dirname(OUTPUT), exist_ok=True)
    with open(OUTPUT, "wb") as fh:
        fh.write(data)
    with open(OUTPUT, "rb") as fh:
        written = fh.read()
    if sha256_hex(written) != sha256_hex(data):
        raise SystemExit("gate: output does not match the source after write")
    print("wrote %s (%d bytes, %dx%d, sha256 %s)"
          % (OUTPUT, len(written), EXPECT_WIDTH, EXPECT_HEIGHT,
             sha256_hex(written)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
