import io
import json
import lzma
from unittest.mock import patch
import unittest

from app import app
from firmware_container import (process_firmware, UnsupportedFirmware, ali_crc32,
                                MAINCODE_SHA256, MAINCODE_SIZE, sha256)
from patcher import (
    CAVE_OFFSET,
    CAVE_STUB,
    MINIMUM_FIRMWARE_SIZE,
    REGISTRATION_SIZE,
    SOURCE_END,
    SOURCE_START,
    TARGET_SLOT,
    FirmwareAlreadyPatched,
    FirmwarePartiallyPatched,
    FirmwareTooSmall,
    detect_patch_status,
    patch_firmware,
)


def sample_firmware():
    """Make a small synthetic image that reaches the real patch offsets."""
    data = bytearray(b"\xff" * MINIMUM_FIRMWARE_SIZE)
    data[TARGET_SLOT:TARGET_SLOT + REGISTRATION_SIZE] = b"\x00" * REGISTRATION_SIZE
    data[SOURCE_START:SOURCE_END] = bytes(range(1, REGISTRATION_SIZE + 1))
    data[CAVE_OFFSET:CAVE_OFFSET + len(CAVE_STUB)] = b"\xff" * len(CAVE_STUB)
    return bytes(data)


class FirmwarePatcherTests(unittest.TestCase):
    def test_patch_is_written_and_verified(self):
        original = sample_firmware()
        patched = patch_firmware(original)
        registration = original[SOURCE_START:SOURCE_END]

        self.assertEqual(len(patched), len(original))
        self.assertEqual(patched[TARGET_SLOT:TARGET_SLOT + REGISTRATION_SIZE], registration)
        self.assertEqual(patched[CAVE_OFFSET:CAVE_OFFSET + len(CAVE_STUB)], CAVE_STUB)
        self.assertEqual(detect_patch_status(patched), "already_patched")
        self.assertEqual(original[CAVE_OFFSET:CAVE_OFFSET + len(CAVE_STUB)], b"\xff" * len(CAVE_STUB))

    def test_repeat_patch_is_rejected(self):
        patched = patch_firmware(sample_firmware())
        with self.assertRaises(FirmwareAlreadyPatched):
            patch_firmware(patched)

    def test_partial_patch_is_not_modified(self):
        partial = bytearray(sample_firmware())
        registration = bytes(partial[SOURCE_START:SOURCE_END])
        partial[TARGET_SLOT:TARGET_SLOT + REGISTRATION_SIZE] = registration
        partial = bytes(partial)

        self.assertEqual(detect_patch_status(partial), "partial")
        with self.assertRaises(FirmwarePartiallyPatched):
            patch_firmware(partial)

    def test_too_small_file_is_rejected(self):
        with self.assertRaises(FirmwareTooSmall):
            patch_firmware(b"too small")


class FlaskUploadTests(unittest.TestCase):
    def setUp(self):
        app.config.update(TESTING=True)
        self.client = app.test_client()

    def test_patch_route_returns_verified_download(self):
        with open("dump202611220912.abs", "rb") as f:
            original = f.read()
        response = self.client.post(
            "/patch",
            data={"firmware": (io.BytesIO(original), "router.bin")},
            content_type="multipart/form-data",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["X-Output-Filename"], "router_patched.bin")
        self.assertEqual(len(response.data), len(original))
        audit = json.loads(response.headers["X-Patch-Audit"])
        self.assertEqual(audit["input_sha256"], sha256(original))
        self.assertEqual(audit["output_sha256"], sha256(response.data))
        with self.assertRaises(FirmwareAlreadyPatched):
            process_firmware(response.data)

    def test_patch_route_stops_on_already_patched_file(self):
        with open("dump202611220912.abs", "rb") as f:
            original = f.read()
        patched, _ = process_firmware(original)
        response = self.client.post(
            "/patch",
            data={"firmware": (io.BytesIO(patched), "router.bin")},
            content_type="multipart/form-data",
        )

        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.get_json()["status"], "already_patched")
        self.assertIn("No output file was created", response.get_json()["message"])

    def test_patch_route_rejects_missing_file(self):
        response = self.client.post("/patch", data={}, content_type="multipart/form-data")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.get_json()["status"], "error")


class RealDumpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open('dump202611220912.abs', 'rb') as f:
            cls.original = f.read()
        cls.output, cls.audit = process_firmware(cls.original)
        cls.offset = 0x22000
        cls.span = 0x2a3000
        cls.maincode = lzma.decompress(cls.original[0x22080:0x2bc381], format=lzma.FORMAT_ALONE)

    def test_crc_known_vector_and_original(self):
        self.assertEqual(ali_crc32(b'123456789'), 0x0376e6e7)
        self.assertEqual(ali_crc32(self.original[0x22010:0x2bc381]), 0x5bcd77fe)
        self.assertEqual(sha256(self.maincode), MAINCODE_SHA256)
        self.assertEqual(len(self.maincode), MAINCODE_SIZE)

    def test_independent_roundtrip_and_partition_preservation(self):
        output = self.output
        self.assertEqual(len(output), 4194304)
        self.assertEqual(output[:self.offset], self.original[:self.offset])
        self.assertEqual(output[self.offset+self.span:], self.original[self.offset+self.span:])
        length = int.from_bytes(output[self.offset+4:self.offset+8], 'big')
        end = self.offset + 16 + length
        self.assertEqual(ali_crc32(output[self.offset+16:end]), int.from_bytes(output[self.offset+12:self.offset+16], 'big'))
        decoded = lzma.decompress(output[self.offset+128:end], format=lzma.FORMAT_ALONE)
        expected = bytearray(self.maincode)
        expected[TARGET_SLOT:TARGET_SLOT+REGISTRATION_SIZE] = self.maincode[SOURCE_START:SOURCE_END]
        expected[CAVE_OFFSET:CAVE_OFFSET+len(CAVE_STUB)] = CAVE_STUB
        self.assertEqual(decoded, expected)
        self.assertEqual(self.audit['output_sha256'], sha256(output))
        self.assertTrue(self.audit['limitation'])

    def test_raw_maincode_and_repeat(self):
        result, audit = process_firmware(self.maincode)
        self.assertEqual(audit['format'], 'extracted maincode')
        self.assertEqual(detect_patch_status(result), 'already_patched')
        with self.assertRaises(FirmwareAlreadyPatched):
            process_firmware(result)
        with self.assertRaises(FirmwareAlreadyPatched):
            process_firmware(self.output)

    def test_corrupt_checksum_and_partition_bounds_rejected(self):
        corrupt = bytearray(self.original)
        corrupt[0x22100] ^= 1
        with self.assertRaises(UnsupportedFirmware):
            process_firmware(corrupt)
        corrupt = bytearray(self.original)
        corrupt[0x22100] ^= 1
        corrupt[0x2200c:0x22010] = ali_crc32(corrupt[0x22010:0x2bc381]).to_bytes(4, 'big')
        with self.assertRaises(UnsupportedFirmware):
            process_firmware(corrupt)
        corrupt = bytearray(self.original)
        corrupt[0x22008:0x2200c] = (0xffffffff).to_bytes(4, 'big')
        with self.assertRaises(UnsupportedFirmware):
            process_firmware(corrupt)
        corrupt = bytearray(self.original)
        corrupt[0x2bc381] = 0
        with self.assertRaises(UnsupportedFirmware):
            process_firmware(corrupt)

    def test_unknown_build_and_partial_are_rejected(self):
        unknown = bytearray(self.maincode)
        unknown[1234] ^= 1
        with self.assertRaises(UnsupportedFirmware):
            process_firmware(unknown)
        partial = bytearray(self.maincode)
        partial[CAVE_OFFSET:CAVE_OFFSET+len(CAVE_STUB)] = CAVE_STUB
        with self.assertRaises(FirmwarePartiallyPatched):
            process_firmware(partial)
        with self.assertRaises(UnsupportedFirmware):
            process_firmware(bytes(4194304))

    def test_oversize_compressed_stream_rejected(self):
        with patch('firmware_container.lzma.compress', return_value=b'\x00' * self.span):
            with self.assertRaises(UnsupportedFirmware):
                process_firmware(self.original)

    def test_web_rejects_unknown(self):
        with app.test_client() as client:
            response = client.post('/patch', data={'firmware': (io.BytesIO(b'x' * 100), 'bad.abs')})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json['status'], 'error')


if __name__ == "__main__":
    unittest.main()
