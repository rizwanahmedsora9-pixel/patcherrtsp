"""ALi M3510C/G RTSP firmware patching logic.

The patch writes the RTSP registration structure to its target slot and places
an 8-byte MIPS return stub in the firmware's code cave.  This module is shared
by the Flask interface and the original command-line workflow.
"""

import os
import struct


TARGET_SLOT = 0x6B91C0
SOURCE_START = 0x6B91CC
REGISTRATION_SIZE = 0x18
SOURCE_END = SOURCE_START + REGISTRATION_SIZE
CAVE_OFFSET = 0x8FD778
CAVE_STUB = struct.pack("<II", 0x03E00008, 0x00000000)
MINIMUM_FIRMWARE_SIZE = CAVE_OFFSET + len(CAVE_STUB)
DEFAULT_INPUT_FILE = "maincode.bin"
DEFAULT_OUTPUT_FILE = "maincode_patched.bin"


class FirmwarePatchError(Exception):
    """Base class for safe, user-facing firmware patch errors."""


class FirmwareTooSmall(FirmwarePatchError):
    """Raised when the firmware does not reach all required patch offsets."""


class FirmwareAlreadyPatched(FirmwarePatchError):
    """Raised when both patch markers are already present."""


class FirmwarePartiallyPatched(FirmwarePatchError):
    """Raised when only one patch marker is present."""


class PatchVerificationError(FirmwarePatchError):
    """Raised if the output does not match the patch that was requested."""


def detect_patch_status(data):
    """Return ``unpatched``, ``already_patched``, or ``partial`` for *data*.

    A completed patch must contain both the copied registration structure and
    the exact code-cave stub.  If only one marker is present, the file is left
    alone rather than silently applying a patch over a potentially modified
    image.
    """
    if len(data) < MINIMUM_FIRMWARE_SIZE:
        raise FirmwareTooSmall(
            "This file is too small for the patch offsets. "
            f"A compatible image must be at least {MINIMUM_FIRMWARE_SIZE:,} bytes."
        )

    registration = data[SOURCE_START:SOURCE_END]
    if len(registration) != REGISTRATION_SIZE:
        raise FirmwareTooSmall("The registration structure is incomplete in this file.")

    cave = data[CAVE_OFFSET:CAVE_OFFSET + len(CAVE_STUB)]

    # The registration source starts 12 bytes into the destination slot. The
    # original patch operation therefore overlaps the source and target. After
    # a successful copy, the source's two 12-byte halves contain the same
    # second half of the copied structure; comparing target to source directly
    # would miss previously patched files because of that overlap.
    source_half = REGISTRATION_SIZE // 2
    registration_is_patched = (
        data[SOURCE_START:SOURCE_START + source_half]
        == data[SOURCE_START + source_half:SOURCE_END]
    )
    cave_is_patched = cave == CAVE_STUB

    if registration_is_patched and cave_is_patched:
        return "already_patched"
    if registration_is_patched or cave_is_patched:
        return "partial"
    return "unpatched"


def patch_firmware(data):
    """Patch a compatible firmware image and return the verified bytes.

    The input is never modified.  Completed patches are rejected so repeat
    uploads cannot produce another output or overwrite a user's existing file.
    """
    status = detect_patch_status(data)
    if status == "already_patched":
        raise FirmwareAlreadyPatched(
            "This firmware is already patched. No changes were made."
        )
    if status == "partial":
        raise FirmwarePartiallyPatched(
            "This firmware looks partially patched or has conflicting patch markers. "
            "It was left unchanged."
        )

    registration = bytes(data[SOURCE_START:SOURCE_END])
    patched = bytearray(data)
    patched[TARGET_SLOT:TARGET_SLOT + REGISTRATION_SIZE] = registration
    patched[CAVE_OFFSET:CAVE_OFFSET + len(CAVE_STUB)] = CAVE_STUB

    if (patched[TARGET_SLOT:TARGET_SLOT + REGISTRATION_SIZE] != registration
            or patched[CAVE_OFFSET:CAVE_OFFSET + len(CAVE_STUB)] != CAVE_STUB
            or detect_patch_status(patched) != "already_patched"):
        raise PatchVerificationError("The patched data did not pass verification.")

    return bytes(patched)


def run_patcher():
    """Run the backwards-compatible terminal patcher."""
    print("=" * 50)
    print("      ALi M3510C/G RTSP FIRMWARE PATCHER")
    print("=" * 50)

    file_path = input(f"Enter firmware file path [default: {DEFAULT_INPUT_FILE}]: ").strip()
    if not file_path:
        file_path = DEFAULT_INPUT_FILE

    if not os.path.isfile(file_path):
        print(f"[-] Error: File '{file_path}' not found in current directory.")
        return

    print(f"[*] Reading '{file_path}'...")
    try:
        with open(file_path, "rb") as firmware_file:
            data = firmware_file.read()
        patched = patch_firmware(data)
    except FirmwareAlreadyPatched as exc:
        print(f"[*] {exc}")
        return
    except FirmwarePatchError as exc:
        print(f"[-] Error: {exc}")
        return
    except OSError as exc:
        print(f"[-] Error reading firmware: {exc}")
        return

    print("[*] Applying RTSP registration structure and code-cave stub...")
    try:
        with open(DEFAULT_OUTPUT_FILE, "wb") as output_file:
            output_file.write(patched)
    except OSError as exc:
        print(f"[-] Error writing output: {exc}")
        return

    size_bytes = len(patched)
    print("[+] Patch applied and verified!")
    print("-" * 50)
    print(f"    - Output File : {DEFAULT_OUTPUT_FILE}")
    print(f"    - Size (Bytes): {size_bytes:,} bytes")
    print(f"    - Size (KB)   : {size_bytes / 1024:.2f} KB")
    print(f"    - Size (MB)   : {size_bytes / (1024 * 1024):.2f} MB")
    print("-" * 50)
    print("[*] Ready for container integration and flashing!")


if __name__ == "__main__":
    run_patcher()
