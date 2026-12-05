import io
import unittest

from app import app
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
        original = sample_firmware()
        response = self.client.post(
            "/patch",
            data={"firmware": (io.BytesIO(original), "router.bin")},
            content_type="multipart/form-data",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["X-Output-Filename"], "router_patched.bin")
        self.assertEqual(detect_patch_status(response.data), "already_patched")

    def test_patch_route_stops_on_already_patched_file(self):
        patched = patch_firmware(sample_firmware())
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


if __name__ == "__main__":
    unittest.main()
