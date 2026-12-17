#!/usr/bin/env python3
"""Local checks for the Deny Everything: The Cat on the Keyboard entry.

Three checks, each run against the real ``main.py`` in a throwaway
folder so nothing here depends on ``/output`` existing:

1. Determinism — running the entry three times in a row produces
   byte-identical output every time.
2. Fidelity — the output file exists and its SHA-256 matches the
   artwork shipped in ``image.jpg``.
3. Gate — the output is a complete JPEG, 1024x1024, no bigger than
   1 MiB, and it ends with the EOI marker.

Run with: ``python3 test_entry.py``
"""

import hashlib
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
MAIN = HERE / "main.py"
SOURCE = HERE / "image.jpg"
EXPECTED_SHA256 = "6550c5a46c4ea6c0e60e6bf1544f2c32ea25f14baa5517e55415addfa457e9c7"
EXPECTED_SIZE = 326_936
EXPECTED_WIDTH = 1024
EXPECTED_HEIGHT = 1024
MAX_BYTES = 1_048_576

# Frame markers whose segment body starts with one precision byte
# and then height and width as two big-endian words each.
SOF_MARKERS = frozenset(
    [0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7,
     0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF]
)


def run_entry(out_path):
    """Execute main.py once, pointing its output at ``out_path``."""
    env = dict(os.environ, OUTPUT_PATH=str(out_path))
    return subprocess.run(
        [sys.executable, str(MAIN)],
        env=env, capture_output=True, text=True, timeout=60,
    )


def sha256_of(path):
    """Hex digest of a file's contents."""
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def jpeg_size(data):
    """Width and height from the first SOF segment, stdlib only."""
    pos = 2
    while pos + 4 <= len(data):
        if data[pos] != 0xFF:
            raise ValueError(f"bad marker prefix at offset {pos}")
        marker = data[pos + 1]
        if marker in (0xD8, 0xD9, 0x01) or 0xD0 <= marker <= 0xD7:
            pos += 2
            continue
        size = (data[pos + 2] << 8) | data[pos + 3]
        if marker in SOF_MARKERS:
            body = data[pos + 4:pos + 2 + size]
            height = (body[1] << 8) | body[2]
            width = (body[3] << 8) | body[4]
            return width, height
        pos += 2 + size
    raise ValueError("no SOF marker found")


class EntryTests(unittest.TestCase):
    def test_deterministic_over_three_runs(self):
        """Three runs, three identical files, no drift at all."""
        with tempfile.TemporaryDirectory() as tmp:
            digests = []
            for n in range(3):
                target = Path(tmp) / f"run-{n}.png"
                result = run_entry(target)
                self.assertEqual(result.returncode, 0, result.stderr)
                digests.append(sha256_of(target))
            self.assertEqual(len(set(digests)), 1,
                             f"runs disagree: {digests}")
            self.assertEqual(digests[0], EXPECTED_SHA256)

    def test_output_exists_and_matches_source(self):
        """The copy exists, is the right size, and is byte-identical."""
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "entry.png"
            result = run_entry(target)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue(target.is_file(), "no output file was written")
            self.assertEqual(target.stat().st_size, EXPECTED_SIZE)
            self.assertEqual(sha256_of(target), EXPECTED_SHA256)
            self.assertEqual(sha256_of(target), sha256_of(SOURCE))

    def test_jpeg_gate(self):
        """Magic, dimensions, byte cap and EOI trailer all hold."""
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "entry.png"
            result = run_entry(target)
            self.assertEqual(result.returncode, 0, result.stderr)
            data = target.read_bytes()
            self.assertTrue(data.startswith(b"\xff\xd8\xff"),
                            "missing JPEG SOI marker")
            self.assertEqual(jpeg_size(data),
                             (EXPECTED_WIDTH, EXPECTED_HEIGHT))
            self.assertLessEqual(len(data), MAX_BYTES)
            self.assertTrue(data.endswith(b"\xff\xd9"),
                            "missing JPEG EOI marker")


if __name__ == "__main__":
    unittest.main(verbosity=2)
