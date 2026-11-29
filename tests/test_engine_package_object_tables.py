import struct
import unittest

from research.engine.audit_package_object_tables import TAG, audit_bytes


def compact(value):
    sign = 0x80 if value < 0 else 0
    value = abs(value)
    first = (value & 0x3F) | sign
    value >>= 6
    result = bytearray()
    if value:
        first |= 0x40
    result.append(first)
    while value:
        byte = value & 0x7F
        value >>= 7
        if value:
            byte |= 0x80
        result.append(byte)
    return bytes(result)


def fstring(value):
    raw = value.encode("latin1") + b"\0"
    return compact(len(raw)) + raw


def synthetic_package(bad_ref=False, licensee=69):
    names = ["None", "Core", "Class", "Foo"]
    name_table = b"".join(
        fstring(name) + struct.pack("<I", 0) for name in names
    )
    import_table = (
        compact(1)
        + compact(2)
        + struct.pack("<i", 0)
        + compact(3)
    )
    export_table = (
        compact(-9 if bad_ref else -1)
        + compact(0)
        + struct.pack("<i", 0)
        + compact(3)
        + struct.pack("<I", 0)
        + compact(0)
    )

    summary_size = 76 if licensee >= 29 else 72
    name_offset = summary_size
    import_offset = name_offset + len(name_table)
    export_offset = import_offset + len(import_table)

    header = bytearray()
    header += struct.pack("<IHHI", TAG, 95, licensee, 1)
    header += struct.pack(
        "<6I",
        len(names),
        name_offset,
        1,
        export_offset,
        1,
        import_offset,
    )
    if licensee >= 29:
        header += struct.pack("<I", 0)
    header += bytes(16)
    header += struct.pack("<I", 1)
    header += struct.pack("<II", 1, len(names))
    if licensee >= 22:
        header += struct.pack("<II", 0, export_offset)
    assert len(header) == summary_size
    return bytes(header) + name_table + import_table + export_table


class PackageObjectTableAuditTests(unittest.TestCase):
    def test_valid_76_byte_summary(self):
        result = audit_bytes(synthetic_package())
        self.assertTrue(result.ok)
        self.assertEqual(result.summary_bytes, 76)
        self.assertEqual(result.imports, 1)
        self.assertEqual(result.exports, 1)

    def test_invalid_object_reference_is_reported(self):
        result = audit_bytes(synthetic_package(bad_ref=True))
        self.assertFalse(result.ok)
        self.assertEqual(result.invalid_object_refs, 1)

    def test_licensee_27_uses_72_byte_summary(self):
        result = audit_bytes(synthetic_package(licensee=27))
        self.assertTrue(result.ok)
        self.assertEqual(result.summary_bytes, 72)


if __name__ == "__main__":
    unittest.main()
