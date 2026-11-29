import hashlib
import struct
import unittest

from research.engine.audit_ibd_integrity import (
    HEADER_SIZE,
    MAGIC,
    RECORD_SIZE,
    audit_bytes,
)


def build_bundle(corrupt_resource_digest=False):
    alignment = 0x20
    logical = b"abcde"
    padding = b"\0" * (alignment - len(logical))
    nres = 1
    nparts = 1
    table_end = HEADER_SIZE + RECORD_SIZE + 4
    data_start = (table_end + alignment - 1) & ~(alignment - 1)
    data = bytearray(data_start + alignment)
    struct.pack_into(
        "<8I",
        data,
        0,
        MAGIC,
        alignment,
        data_start,
        alignment,
        len(logical),
        len(logical),
        nres,
        nparts,
    )
    record = HEADER_SIZE
    struct.pack_into(
        "<5I",
        data,
        record,
        data_start,
        len(logical),
        len(padding),
        0,
        1,
    )
    digest = hashlib.sha1(logical + padding).digest()
    if corrupt_resource_digest:
        digest = bytes([digest[0] ^ 1]) + digest[1:]
    data[record + 0x14 : record + 0x28] = digest
    data[record + 0x28] = 8
    data[record + 0x29 : record + 0x2E] = b"test\0"
    struct.pack_into("<I", data, HEADER_SIZE + RECORD_SIZE, len(logical))
    data[data_start : data_start + len(logical)] = logical
    data[data_start + len(logical) :] = padding
    header = bytearray(data[:data_start])
    header[0x20:0x34] = b"\0" * 20
    data[0x20:0x34] = hashlib.sha1(header).digest()
    return bytes(data)


class IbdIntegrityAuditTests(unittest.TestCase):
    def test_synthetic_writer_layout_passes(self):
        result = audit_bytes(build_bundle(), "synthetic")
        self.assertTrue(result.ok)
        self.assertEqual(result.resource_sha1_ok, 1)
        self.assertEqual(result.part_sum_ok, 1)
        self.assertEqual(result.zero_padding_resources, 0)

    def test_resource_digest_includes_alignment_padding(self):
        data = bytearray(build_bundle())
        record = HEADER_SIZE
        offset, size = struct.unpack_from("<2I", data, record)
        payload_digest = hashlib.sha1(data[offset : offset + size]).digest()
        self.assertNotEqual(
            payload_digest, data[record + 0x14 : record + 0x28]
        )

    def test_corrupt_resource_digest_is_reported(self):
        result = audit_bytes(
            build_bundle(corrupt_resource_digest=True), "synthetic"
        )
        self.assertFalse(result.ok)
        self.assertEqual(result.resource_sha1_ok, 0)


if __name__ == "__main__":
    unittest.main()
