import unittest

from research.engine.audit_property_tags import (
    Cursor,
    read_property_tag,
    read_stateframe_prefix,
    read_tag_stream,
)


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


def array_index(value):
    if value <= 0x7F:
        return bytes([value])
    if value <= 0x3FFF:
        return bytes([0x80 | (value >> 8), value & 0xFF])
    if value > 0x3FFFFFFF:
        raise ValueError
    return bytes([
        0xC0 | ((value >> 24) & 0x3F),
        (value >> 16) & 0xFF,
        (value >> 8) & 0xFF,
        value & 0xFF,
    ])


class PropertyTagAuditTests(unittest.TestCase):
    def setUp(self):
        self.names = ["None", "Enabled", "Location", "Vector", "Values"]

    def test_bool_value_is_in_info_and_has_zero_payload(self):
        raw = compact(1) + bytes([0xD3, 0])
        tag = read_property_tag(Cursor(raw), self.names)
        self.assertEqual(tag.type_name, "BoolProperty")
        self.assertTrue(tag.bool_value)
        self.assertEqual(tag.size, 0)
        self.assertEqual(tag.array_index, 0)

    def test_struct_tag_carries_struct_name_and_fixed_size(self):
        raw = compact(2) + bytes([0x3A]) + compact(3)
        tag = read_property_tag(Cursor(raw), self.names)
        self.assertEqual(tag.type_name, "StructProperty")
        self.assertEqual(tag.struct_name, "Vector")
        self.assertEqual(tag.size, 12)

    def test_array_index_widths(self):
        for value in (0x7F, 0x1234, 0x1234567):
            with self.subTest(value=value):
                raw = compact(4) + bytes([0xD2, 1]) + array_index(value)
                tag = read_property_tag(Cursor(raw), self.names)
                self.assertEqual(tag.type_name, "IntProperty")
                self.assertEqual(tag.size, 1)
                self.assertEqual(tag.array_index, value)

    def test_tag_stream_skips_values_and_stops_at_none(self):
        raw = (
            compact(1) + bytes([0xD3, 0])
            + compact(2) + bytes([0x3A]) + compact(3) + bytes(12)
            + compact(0)
        )
        result = read_tag_stream(raw, 0, len(raw), self.names)
        self.assertEqual(result.tags, 2)
        self.assertEqual(result.value_bytes, 12)
        self.assertEqual(result.type_counts["BoolProperty"], 1)
        self.assertEqual(result.type_counts["StructProperty"], 1)
        self.assertEqual(result.bytes_through_terminator, len(raw))

    def test_invalid_type_is_rejected(self):
        raw = compact(1) + bytes([0x00])
        with self.assertRaisesRegex(ValueError, "invalid property type 0"):
            read_property_tag(Cursor(raw), self.names)

    def test_stateframe_non_null_node_prefix(self):
        raw = (
            compact(-3)
            + compact(-3)
            + bytes.fromhex("ffffffffffffffff")
            + bytes.fromhex("78563412")
            + compact(-1)
        )
        prefix = read_stateframe_prefix(Cursor(raw), nimports=3, nexports=1)
        self.assertEqual(prefix.node_ref, -3)
        self.assertEqual(prefix.state_node_ref, -3)
        self.assertEqual(prefix.probe_mask, 0xFFFFFFFFFFFFFFFF)
        self.assertEqual(prefix.trailing_word, 0x12345678)
        self.assertEqual(prefix.code_offset, -1)
        self.assertEqual(prefix.bytes_consumed, len(raw))

    def test_stateframe_null_node_path_is_not_guessed(self):
        raw = compact(0) + compact(0) + bytes(12)
        with self.assertRaisesRegex(ValueError, "null-Node"):
            read_stateframe_prefix(Cursor(raw), nimports=0, nexports=0)

    def test_stateframe_object_reference_bounds(self):
        raw = compact(-4) + compact(-1) + bytes(12) + compact(-1)
        with self.assertRaisesRegex(ValueError, "Node reference"):
            read_stateframe_prefix(Cursor(raw), nimports=3, nexports=0)


if __name__ == "__main__":
    unittest.main()
