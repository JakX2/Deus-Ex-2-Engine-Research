import struct
import unittest
from collections import Counter
from types import SimpleNamespace

from research.engine.audit_auxiliary_properties import (
    Registry, read_records, read_reference_list, read_element,
)
from research.engine.audit_property_tags import Cursor


class AuxiliaryPropertyTests(unittest.TestCase):
    def test_sized_records_and_reference_list(self):
        raw = (struct.pack("<Ii", 0x0002002D, 2)
               + struct.pack("<i", 1) + b"\x00"
               + struct.pack("<i", 1) + b"\x81"
               + struct.pack("<Ii", 0, 2) + b"\x01\x81")
        r = Cursor(raw)
        records = read_records(r)
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0].identifier, 0x0002002D)
        self.assertEqual([raw[a:b] for a, b in records[0].elements],
                         [b"\x00", b"\x81"])
        self.assertEqual(read_reference_list(r, 1, 1), 2)
        self.assertEqual(r.at, len(raw))

    def test_negative_size_refused(self):
        with self.assertRaises(ValueError):
            read_records(Cursor(struct.pack("<Iii", 1, 1, -1) + bytes(4)))

    def test_truncated_payload_refused(self):
        with self.assertRaises(ValueError):
            read_records(Cursor(struct.pack("<Iii", 1, 1, 3) + b"x"))

    def test_missing_terminator_refused(self):
        with self.assertRaises(ValueError):
            read_records(Cursor(struct.pack("<Ii", 1, 0)))

    def test_reference_outside_tables(self):
        with self.assertRaises(ValueError):
            read_reference_list(Cursor(struct.pack("<i", 1) + b"\x02"), 0, 1)

    def test_identifier_ignores_only_top_two_flags(self):
        registry = Registry.__new__(Registry)
        definition = SimpleNamespace(
            descriptor=SimpleNamespace(word_58=0x0002002D)
        )
        registry.ids = {0x2D: [definition]}
        self.assertIs(registry.definition(0x4002002D), definition)
        with self.assertRaises(ValueError):
            registry.definition(0x0004002D)
        registry.ids[0x2D].append(definition)
        with self.assertRaises(ValueError):
            registry.definition(0x0002002D)

    def test_untagged_bool_consumes_one_byte(self):
        r = Cursor(b"\x01")
        read_element(None, None, r, SimpleNamespace(kind="BoolProperty"),
                     Counter())
        self.assertEqual(r.at, 1)

    def test_qualified_inheritance_and_ambiguity(self):
        registry = Registry.__new__(Registry)
        parent, child = ("engine", "actor"), ("game", "pawn")
        definition = object()
        registry.owners = {child: [parent], parent: [None]}
        registry.schema = SimpleNamespace(properties={(parent, "p"): [definition]})
        self.assertIs(registry.member(child, "P"), definition)
        registry.owners[child].append(parent)
        self.assertIsNone(registry.member(child, "P"))


if __name__ == "__main__":
    unittest.main()
