import unittest

from research.engine.audit_property_values import audit_stream, read_values


class PropertyValueAuditTests(unittest.TestCase):
    names = ["None", "Value", "Vector", "X"]

    def audit(self, raw, *, imports=2, exports=1, depth=32):
        values, after = read_values(raw, 0, len(raw), self.names)
        self.assertEqual(after, len(raw))
        return audit_stream(raw, values, self.names, imports, exports, depth)

    def test_nested_struct_exact(self):
        # Struct tag explicit size, then one FloatProperty and None.
        nested = bytes([3, 0x24, 0, 0, 128, 63, 0])
        raw = bytes([1, 0x5A, 2, len(nested)]) + nested + bytes([0])
        counts = self.audit(raw)
        self.assertEqual(counts["struct_exact"], 1)
        self.assertEqual(counts["scalar_exact"], 1)
        self.assertEqual(counts["nested_tags"], 1)
        self.assertEqual(counts["max_depth"], 1)

    def test_struct_trailing_byte_rejected(self):
        counts = self.audit(bytes([1, 0x1A, 2, 0, 0, 0]))
        self.assertEqual(counts["invalid_type_10"], 1)
        self.assertEqual(counts["struct_exact"], 0)

    def test_nested_depth_limit(self):
        nested = bytes([3, 0x24, 0, 0, 128, 63, 0])
        raw = bytes([1, 0x5A, 2, len(nested)]) + nested + bytes([0])
        counts = self.audit(raw, depth=0)
        self.assertEqual(counts["invalid_type_10"], 1)

    def test_object_reference_bounds_and_exact_length(self):
        self.assertEqual(self.audit(bytes([1, 5, 0x82, 0]))["scalar_exact"], 1)
        self.assertEqual(self.audit(bytes([1, 5, 0x83, 0]))["invalid_type_5"], 1)
        self.assertEqual(self.audit(bytes([1, 0x15, 0, 0, 0]))["invalid_type_5"], 1)

    def test_tagged_bool_zero_payload(self):
        self.assertEqual(self.audit(bytes([1, 0xD3, 0, 0]))["scalar_exact"], 1)
        self.assertEqual(self.audit(bytes([1, 0x03, 1, 0]))["invalid_type_3"], 1)

    def test_array_only_validates_prefix(self):
        counts = self.audit(bytes([1, 0x19, 3, 99, 0]))
        self.assertEqual(counts["array_prefix"], 1)
        self.assertEqual(counts["array_elements_declared"], 3)
        self.assertEqual(counts["array_unclassified_bytes"], 1)
        self.assertEqual(counts["scalar_exact"], 0)
        self.assertEqual(self.audit(bytes([1, 0x19, 0, 99, 0]))["invalid_type_9"], 1)

    def test_string_narrow_wide_and_empty(self):
        for value in (bytes([2, 65, 0]), bytes([0x82, 65, 0, 0, 0]), bytes([0])):
            with self.subTest(value=value):
                counts = self.audit(bytes([1, 0x5D, len(value)]) + value + bytes([0]))
                self.assertEqual(counts["scalar_exact"], 1)
        self.assertEqual(self.audit(bytes([1, 0x1D, 1, 65, 0]))["invalid_type_13"], 1)

    def test_fixed_width_mismatch(self):
        self.assertEqual(self.audit(bytes([1, 0x02, 0, 0]))["invalid_type_2"], 1)

    def test_unresolved_type_is_not_validated(self):
        counts = self.audit(bytes([1, 0x07, 0, 0]))
        self.assertEqual(counts["unresolved"], 1)
        self.assertEqual(counts["scalar_exact"], 0)


if __name__ == "__main__":
    unittest.main()
