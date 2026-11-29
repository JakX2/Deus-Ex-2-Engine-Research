import struct
import unittest

from research.engine.audit_property_tags import Cursor
from research.engine.audit_textbuffer import read_tail


class TextBufferTailTests(unittest.TestCase):
    def test_narrow(self):
        raw = struct.pack("<ii", 2, 3) + b"\x04abc\x00"
        self.assertEqual(read_tail(Cursor(raw, 0, len(raw))), (2, 3, 4, 4))

    def test_wide(self):
        raw = bytes(8) + b"\x82a\x00\x00\x00"
        self.assertEqual(read_tail(Cursor(raw, 0, len(raw))), (0, 0, -2, 4))

    def test_empty(self):
        raw = bytes(9)
        self.assertEqual(read_tail(Cursor(raw, 0, len(raw))), (0, 0, 0, 0))

    def test_missing_terminator(self):
        raw = bytes(8) + b"\x01a"
        with self.assertRaises(ValueError):
            read_tail(Cursor(raw, 0, len(raw)))

    def test_trailing_bytes(self):
        raw = bytes(10)
        with self.assertRaises(ValueError):
            read_tail(Cursor(raw, 0, len(raw)))
