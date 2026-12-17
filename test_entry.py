#!/usr/bin/env python3
"""Local gate tests for the Cat on the Keyboard entry.

Three checks, run with ``python3 test_entry.py`` from this directory:

1. determinism — running main.py three times writes the same bytes;
2. output exists and its SHA-256 matches the source image;
3. the output is a valid whole JPEG, 1024x1024, at most 1 MiB,
   with SOI magic and an EOI marker.
"""

import hashlib
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SOURCE = os.path.join(HERE, "image.jpg")
OUTPUT = "/output/entry.png"
EXPECT_SHA256 = "6550c5a46c4ea6c0e60e6bf1544f2c32ea25f14baa5517e55415addfa457e9c7"
MAX_BYTES = 1_048_576


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 16), b""):
            digest.update(chunk)
    return digest.hexdigest()


def run_main():
    proc = subprocess.run(
        [sys.executable, os.path.join(HERE, "main.py")],
        capture_output=True, text=True, cwd=HERE)
    if proc.returncode != 0:
        raise AssertionError(
            "main.py exited %d: %s" % (proc.returncode, proc.stderr.strip()))
    return proc.stdout.strip()


def jpeg_dimensions(data):
    """(width, height) from the first SOF marker, or None."""
    if len(data) < 4 or data[:2] != b"\xff\xd8":
        return None
    pos = 2
    while pos + 4 <= len(data):
        if data[pos] != 0xFF:
            return None
        marker = data[pos + 1]
        if marker in (0xD9, 0xDA):
            return None
        if marker == 0x01 or 0xD0 <= marker <= 0xD7:
            pos += 2
            continue
        seg_len = (data[pos + 2] << 8) | data[pos + 3]
        if seg_len < 2 or pos + 2 + seg_len > len(data):
            return None
        if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7,
                      0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
            payload = data[pos + 4:pos + 2 + seg_len]
            if len(payload) < 5:
                return None
            return ((payload[3] << 8) | payload[4],
                    (payload[1] << 8) | payload[2])
        pos += 2 + seg_len
    return None


def test_determinism():
    hashes = []
    for _ in range(3):
        run_main()
        hashes.append(sha256_file(OUTPUT))
    assert len(set(hashes)) == 1, "output differs between runs: %r" % hashes
    assert hashes[0] == EXPECT_SHA256, "output hash is not the source hash"


def test_output_matches_source():
    run_main()
    assert os.path.exists(OUTPUT), "no output file"
    assert sha256_file(OUTPUT) == sha256_file(SOURCE), \
        "output bytes differ from the source image"


def test_valid_jpeg():
    run_main()
    with open(OUTPUT, "rb") as fh:
        data = fh.read()
    assert len(data) <= MAX_BYTES, "output is %d bytes, over 1 MiB" % len(data)
    assert data[:2] == b"\xff\xd8", "missing SOI magic"
    assert data.endswith(b"\xff\xd9"), "missing EOI marker"
    assert jpeg_dimensions(data) == (1024, 1024), \
        "dimensions are not 1024x1024"


def main():
    tests = [test_determinism, test_output_matches_source, test_valid_jpeg]
    passed = 0
    for test in tests:
        test()
        passed += 1
        print("PASS %s" % test.__name__)
    print("%d/%d pass" % (passed, len(tests)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
