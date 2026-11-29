import struct
import unittest

from research.engine.audit_property_descriptors import read_descriptor


class DescriptorTests(unittest.TestCase):
    def read(self, raw, kind="ArrayProperty"):
        return read_descriptor(raw, 0, len(raw), ["None"], kind, 69, 1, 2)

    def fixture(self, flags=0, suffix=b"\x02"):
        return (b"\x00" + bytes(8) + b"\x00\x01"
                + struct.pack("<III", 1, flags, 0)
                + b"\x00" + bytes(4) + suffix)

    def test_array_reference(self):
        d = self.read(self.fixture())
        self.assertEqual(d.array_dim, 1)
        self.assertEqual(d.next_field, 1)
        self.assertEqual(d.extra_refs, (2,))

    def test_optional_string(self):
        d = self.read(self.fixture(0x02000000, b"\x02A\x00\x02"))
        self.assertTrue(d.has_optional_string)

    def test_unknown_auxiliary_list(self):
        raw = bytearray(self.fixture())
        raw[1] = 1
        with self.assertRaisesRegex(ValueError, "auxiliary"):
            self.read(bytes(raw))

    def test_reference_out_of_bounds(self):
        with self.assertRaisesRegex(ValueError, "reference"):
            self.read(self.fixture(suffix=b"\x03"))

    def test_trailing_bytes_rejected(self):
        with self.assertRaisesRegex(ValueError, "full export"):
            self.read(self.fixture(suffix=b"\x02\x00"))

    def test_class_two_refs(self):
        self.assertEqual(
            self.read(self.fixture(suffix=b"\x81\x02"), "ClassProperty").extra_refs,
            (-1, 2),
        )

    def test_bool_no_mask_in_package_path(self):
        self.assertEqual(self.read(self.fixture(suffix=b""), "BoolProperty").extra_refs, ())


if __name__ == "__main__":
    unittest.main()
