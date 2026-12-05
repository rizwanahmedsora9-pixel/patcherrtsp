# ALi M3510C/G RTSP Firmware Patcher

A small Flask interface for the existing firmware patcher, with a safe upload flow:

1. Upload a firmware image.
2. The patcher checks the image size and looks for both patch markers first.
3. If it is already patched, it reports that and creates no output. If only one marker is present, it stops without changing the image.
4. If it is unpatched, it writes the RTSP registration structure and MIPS return stub, verifies both regions, and offers the patched image as a download.

The upload is not saved to a firmware library. Only use firmware intended for ALi M3510C/G hardware, and keep a backup of the original.

## Run the web interface

```bash
python -m venv .venv
source .venv/bin/activate       # Windows: .venv\Scripts\activate
python -m pip install -r requirements.txt
python app.py
```

Open `http://127.0.0.1:5000`. The server binds to `0.0.0.0` so it can also be used in a hosted preview. Uploads are limited to 128 MB.

## Keep using the command-line patcher

```bash
python patcher.py
```

It prompts for a firmware path (defaults to `maincode.bin`) and saves an unpatched image as `maincode_patched.bin` in the current directory. It now uses the same already-patched and verification checks as the Flask interface.

## Run tests

```bash
python -m unittest discover -s tests -v
```

Tests use synthetic binary data and do not require a real firmware image.
