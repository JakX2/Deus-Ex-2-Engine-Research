import unittest

from research.engine.audit_array_schema import Schema, read_array


class ArraySchemaTests(unittest.TestCase):
    def read(self, raw, kind):
        return read_array(raw, 0, len(raw), ["None"], 2, 1, kind)

    def test_object_elements(self):
        self.assertEqual(self.read(b"\x03\x00\x82\x01", "ObjectProperty"), 3)

    def test_invalid_reference(self):
        with self.assertRaisesRegex(ValueError, "reference"):
            self.read(b"\x01\x83", "ObjectProperty")

    def test_struct_elements(self):
        self.assertEqual(self.read(b"\x02\x00\x00", "StructProperty"), 2)

    def test_array_exact_end(self):
        with self.assertRaisesRegex(ValueError, "full payload"):
            self.read(b"\x00\x00", "StructProperty")

    def test_missing_struct_terminator(self):
        with self.assertRaises(ValueError):
            self.read(b"\x02\x00", "StructProperty")

    def test_unsupported_type(self):
        with self.assertRaisesRegex(ValueError, "not supported"):
            self.read(b"\x00", "FloatProperty")

    def test_inheritance_and_missing_ancestor(self):
        schema = Schema([])
        child, parent = ("pkg", "child"), ("pkg", "parent")
        schema.classes[child].append(parent)
        schema.classes[parent].append(None)
        marker = object()
        schema.properties[parent, "test"].append(marker)
        self.assertEqual(schema.lookup(child, "Test"), (marker, "resolved"))
        del schema.classes[parent]
        self.assertEqual(schema.lookup(child, "Test"), (None, "missing_class"))

    def test_ambiguous_definition(self):
        schema = Schema([])
        cls = ("pkg", "class")
        schema.classes[cls].append(None)
        schema.properties[cls, "test"].extend([object(), object()])
        self.assertEqual(schema.lookup(cls, "test"), (None, "ambiguous_property"))

    def test_class_cycle(self):
        schema = Schema([])
        cls = ("pkg", "class")
        schema.classes[cls].append(cls)
        self.assertEqual(schema.lookup(cls, "test"), (None, "class_cycle"))


if __name__ == "__main__":
    unittest.main()
