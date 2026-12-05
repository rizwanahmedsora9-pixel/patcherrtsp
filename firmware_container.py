"""Conservative support for the ALi chunk layout in the supplied 4 MiB dump.

This is not a generic ABS format implementation. A fixed-offset code patch is
only safe for the exact maincode build whose digest is recorded below.
"""
import hashlib
import lzma

from patcher import (CAVE_OFFSET, CAVE_STUB, REGISTRATION_SIZE, SOURCE_END,
                     SOURCE_START, TARGET_SLOT, FirmwarePatchError,
                     FirmwareAlreadyPatched, FirmwarePartiallyPatched,
                     PatchVerificationError, detect_patch_status, patch_firmware)

IMAGE_SIZE = 4 * 1024 * 1024
MAINCODE_SIZE = 0x952118
MAINCODE_SHA256 = '76f025bddfdaace40eb42f4706e49c9f585c13557dd166d37c72bb313db4bb2b'
ORIGINAL_SLOT = bytes.fromhex('000000000000000000000000e81538802416388024173880')
ORIGINAL_CAVE = bytes(8)
HEADER_SIZE = 0x80


class UnsupportedFirmware(FirmwarePatchError):
    """The image cannot be proven compatible or is malformed."""


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def _crc_table():
    table = []
    for i in range(256):
        value = i << 24
        for _ in range(8):
            value = ((value << 1) ^ (0x04c11db7 if value & 0x80000000 else 0)) & 0xffffffff
        table.append(value)
    return table


_CRC_TABLE = _crc_table()


def ali_crc32(data):
    """CRC-32/MPEG-2, as used by the checked maincode chunk."""
    crc = 0xffffffff
    for byte in data:
        crc = ((crc << 8) & 0xffffffff) ^ _CRC_TABLE[((crc >> 24) ^ byte) & 0xff]
    return crc


def _check_build(data):
    if len(data) != MAINCODE_SIZE:
        raise UnsupportedFirmware('Unsupported maincode size; this patch is only validated for the supplied firmware build.')
    normalized = bytearray(data)
    normalized[TARGET_SLOT:TARGET_SLOT + REGISTRATION_SIZE] = ORIGINAL_SLOT
    normalized[CAVE_OFFSET:CAVE_OFFSET + len(CAVE_STUB)] = ORIGINAL_CAVE
    if sha256(normalized) != MAINCODE_SHA256:
        raise UnsupportedFirmware('Unsupported maincode build: the fixed patch offsets have not been validated for this firmware.')
    status = detect_patch_status(data)
    slot = data[TARGET_SLOT:TARGET_SLOT + REGISTRATION_SIZE]
    cave = data[CAVE_OFFSET:CAVE_OFFSET + len(CAVE_STUB)]
    patched_slot = ORIGINAL_SLOT[12:] + bytes.fromhex('580000004000000010000000')
    if status == 'already_patched' and slot == patched_slot and cave == CAVE_STUB:
        raise FirmwareAlreadyPatched('This firmware is already patched. No changes were made.')
    if status != 'unpatched' or slot != ORIGINAL_SLOT or cave != ORIGINAL_CAVE:
        raise FirmwarePartiallyPatched('The patch regions are modified or only partly patched. The firmware was left unchanged.')


def _find_maincode(data):
    if len(data) != IMAGE_SIZE:
        raise UnsupportedFirmware('Only the validated 4 MiB ABS dump or its extracted maincode is supported.')
    offset = 0
    found = []
    for _ in range(256):
        if offset + HEADER_SIZE > len(data):
            raise UnsupportedFirmware('Invalid partition header boundary.')
        h = data[offset:offset + HEADER_SIZE]
        if (h[0] ^ h[1]) != 0xff and offset != 0:  # bootloader uses a different ID
            raise UnsupportedFirmware('Invalid ALi partition identifier.')
        length = int.from_bytes(h[4:8], 'big')
        step = int.from_bytes(h[8:12], 'big')
        name = h[16:32].split(b'\x00', 1)[0].rstrip(b'\xff')
        if name == b'maincode':
            found.append((offset, length, step))
        if not step:
            break
        if step < HEADER_SIZE or offset + step > len(data):
            raise UnsupportedFirmware('Invalid ALi partition span.')
        offset += step
    else:
        raise UnsupportedFirmware('Too many partitions in image.')
    if len(found) != 1:
        raise UnsupportedFirmware('Exactly one maincode partition is required.')
    offset, length, span = found[0]
    if data[offset:offset+4] != b'\x01\xfe\x01\x01' or span < HEADER_SIZE or length < 112 or 16 + length > span:
        raise UnsupportedFirmware('Unsupported or invalid maincode partition header.')
    end = offset + 16 + length
    if data[end:offset + span] != b'\xff' * (offset + span - end):
        raise UnsupportedFirmware('Maincode partition padding contains unexpected data; cannot safely rebuild it.')
    expected_crc = int.from_bytes(data[offset+12:offset+16], 'big')
    if ali_crc32(data[offset+16:end]) != expected_crc:
        raise UnsupportedFirmware('Maincode partition checksum is invalid.')
    return offset, length, span


def _extract(data, offset, length):
    stream = data[offset + HEADER_SIZE:offset + 16 + length]
    # ALi stores a normal LZMA-alone stream with a known 64-bit size.
    if len(stream) < 13 or stream[:5] != b'\x6c\x00\x00\x80\x00' or int.from_bytes(stream[5:13], 'little') != MAINCODE_SIZE:
        raise UnsupportedFirmware('Unsupported maincode compression parameters or size.')
    try:
        decoder = lzma.LZMADecompressor(format=lzma.FORMAT_ALONE, memlimit=64 * 1024 * 1024)
        result = decoder.decompress(stream, max_length=MAINCODE_SIZE + 1)
    except lzma.LZMAError as exc:
        raise UnsupportedFirmware('The maincode LZMA stream is corrupt.') from exc
    if len(result) != MAINCODE_SIZE or not decoder.eof or len(decoder.unused_data) > 6:
        raise UnsupportedFirmware('The maincode LZMA stream is incomplete or contains unexpected trailing data.')
    return result


def process_firmware(data):
    """Return (patched bytes, audit). Reject unknown builds before any output."""
    is_container = len(data) == IMAGE_SIZE
    if is_container:
        offset, length, span = _find_maincode(data)
        maincode = _extract(data, offset, length)
    else:
        maincode = data
    _check_build(maincode)
    patched_maincode = patch_firmware(maincode)
    # Verify that only the two intended ranges changed.
    expected = bytearray(maincode)
    expected[TARGET_SLOT:TARGET_SLOT+REGISTRATION_SIZE] = maincode[SOURCE_START:SOURCE_END]
    expected[CAVE_OFFSET:CAVE_OFFSET+len(CAVE_STUB)] = CAVE_STUB
    if patched_maincode != bytes(expected):
        raise PatchVerificationError('Unexpected maincode modifications detected.')
    audit = {
        'format': 'ALi ABS (4 MiB)' if is_container else 'extracted maincode',
        'input_sha256': sha256(data), 'input_maincode_sha256': sha256(maincode),
        'output_maincode_sha256': sha256(patched_maincode),
        'maincode_size': len(maincode),
        'patch_offsets': ['0x6b91c0 (24 bytes)', '0x8fd778 (8 bytes)'],
        'checks': ['known maincode build and original patch bytes', 'only intended maincode ranges changed'],
        'limitation': 'Byte-level verification only; booting and RTSP operation have not been tested on hardware.',
    }
    if is_container:
        filters = [{'id': lzma.FILTER_LZMA1, 'dict_size': 8388608, 'lc': 0, 'lp': 2, 'pb': 2,
                    'mode': lzma.MODE_NORMAL, 'mf': lzma.MF_BT4, 'nice_len': 64}]
        stream = bytearray(lzma.compress(patched_maincode, format=lzma.FORMAT_ALONE, filters=filters))
        stream[5:13] = len(patched_maincode).to_bytes(8, 'little')
        new_length = 112 + len(stream)
        if 16 + new_length > span:
            raise UnsupportedFirmware('Recompressed maincode does not fit in its original partition; no output was created.')
        result = bytearray(data)
        result[offset+4:offset+8] = new_length.to_bytes(4, 'big')
        result[offset+HEADER_SIZE:offset+span] = bytes(stream) + b'\xff' * (span - HEADER_SIZE - len(stream))
        crc = ali_crc32(result[offset+16:offset+16+new_length])
        result[offset+12:offset+16] = crc.to_bytes(4, 'big')
        result = bytes(result)
        # Parse the completed image anew, validate its checksum and decompress it.
        check_offset, check_length, check_span = _find_maincode(result)
        if (check_offset, check_length, check_span) != (offset, new_length, span) or _extract(result, offset, new_length) != patched_maincode:
            raise PatchVerificationError('Rebuilt maincode did not pass round-trip verification.')
        if result[:offset] != data[:offset] or result[offset+span:] != data[offset+span:]:
            raise PatchVerificationError('Data outside maincode changed unexpectedly.')
        audit.update(partition_offset=f'0x{offset:x}', partition_span=span,
                     original_compressed_bytes=length-112, output_compressed_bytes=len(stream),
                     output_partition_crc32=f'{crc:08x}')
        audit['checks'] += ['input and output maincode CRC-32/MPEG-2', 'recompressed maincode round trip', 'all bytes outside maincode partition unchanged']
    else:
        result = patched_maincode
    audit['output_sha256'] = sha256(result)
    return result, audit
