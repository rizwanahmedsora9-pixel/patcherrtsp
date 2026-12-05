# ALi M3510C/G RTSP Firmware Patcher

Patch the **4 MiB ALi ABS dump** directly, or the extracted `maincode.bin`. The
patcher follows the partition chain, verifies the maincode checksum, extracts
its LZMA stream, applies the two existing edits, recompresses it and rebuilds the
same-size ABS. It then parses and decompresses the result again and checks that
all bytes outside the maincode partition are unchanged. A JSON audit records
hashes, offsets, checks and the hardware-testing limitation.

## Important safety and compatibility limits

- Fixed patch offsets are **build-specific**. Only the exact maincode build in
  `dump202611220912.abs` is accepted (also in extracted form). Other builds,
  partially patched images, malformed partitions and bad checksums are rejected.
  Different dump contents outside that maincode are not individually certified.
- This is byte-level verification, **not a hardware test**. No receiver boot,
  firmware upgrade, flash layout, or RTSP operation has been tested. Flashing
  may brick the device. Keep the original dump and a proven recovery method.
- The ABS output rewrites the compressed maincode partition and its length and
  CRC, not just the two raw byte ranges. It preserves the rest of the dump,
  including device-specific data. Treat both the original and patched dumps
  as private. The server does not save uploads to a firmware library.
- See [research/AUDIT.md](research/AUDIT.md) for the evidence and remaining unknowns.

## Web interface

```bash
python -m venv .venv
source .venv/bin/activate       # Windows: .venv\Scripts\activate
python -m pip install -r requirements.txt
python app.py
```

Open `http://127.0.0.1:5000`. Select the original ABS or extracted maincode;
review and download the audit JSON as well as the patched file. The server
binds to `0.0.0.0`; do not expose it to untrusted users. Upload limit: 128 MiB.

## Command line

```bash
python patcher.py
```

Enter the path to the ABS or maincode (default `maincode.bin`). The output is
written alongside the input with `_patched` before its extension. A required
`<output>.audit.json` is written alongside it. Existing output or audit files
are not overwritten.

## Tests

```bash
python -m unittest discover -s tests -v
```

The suite includes the provided dump: independent extraction, checksum,
round-trip comparison, preservation outside the partition, repeat-patch and
rejection cases, and the web upload path.
