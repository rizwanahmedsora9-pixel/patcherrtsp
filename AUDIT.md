# Audit: supplied firmware dump

## Scope and findings

The repository's `dump202611220912.abs` was inspected and round-trip tested
in software. Its size is 4,194,304 bytes and its SHA-256 is
`469a1f0be5600b3bd69962105c54774256607d3cd6268993ccbb1812e39b00f6`.

- Following the ALi chunk chain finds `maincode` at `0x22000`, with a
  `0x80`-byte header and a `0x2a3000`-byte partition span. Its compressed
  payload begins at `0x22080`. The next partition begins at `0x2c5000`.
- The stored big-endian length `0x29a371` counts bytes after the first 16
  header bytes. The original checksum `0x5bcd77fe` matches CRC-32/MPEG-2 over
  that region. The implementation is also checked against the standard
  `123456789` test vector (`0x0376e6e7`).
- The payload is an LZMA-alone stream: property byte `0x6c`, 8 MiB dictionary,
  little-endian uncompressed size 9,773,336 bytes (`0x952118`). It decompresses
  without a separate decryption step. Its SHA-256 is
  `76f025bddfdaace40eb42f4706e49c9f585c13557dd166d37c72bb313db4bb2b`.
- The patch copies 24 bytes from `0x6b91cc` to `0x6b91c0` and writes the
  existing 8-byte MIPS return stub at `0x8fd778`. The ranges overlap on the
  registration copy. The original bytes and full build identity are checked
  before writing. An independent test reconstructs the expected result and
  compares the **entire** decompressed maincode.
- One locally generated output was exactly 4,194,304 bytes. Its decompressed
  maincode SHA-256 was
  `8b7f1ae741a139273b5d0d2cc805da76e80c0cf026413ab3468a48046befae22`.
  Its recompressed payload was 2,724,933 bytes, within the partition, and the
  updated maincode CRC was `5286c620`. Its complete SHA-256 was
  `134c690ce50bbf48add38ea2e604720d6f8b9e3461eda152b2a0adce9cc48b6d`.
  Compressed output hashes may vary with the LZMA implementation; use the
  per-run audit. The new checksum, independent decompression, exact edits and
  every byte outside the maincode partition were verified.

## What this does not prove

These tests do not prove that the device accepts the rebuilt partition or
boots, that the image is suitable for any particular flashing method, or that
RTSP actually functions. The original patch's runtime behavior has not been
validated on the receiver. No whole-image signature or device-specific flash
requirements were established. Do not treat the software checks as a guarantee
against bricking; keep a backup and a tested recovery method. Only the supplied
maincode build is supported. Other partitions can contain device-specific data
and are not validated for hardware compatibility.
