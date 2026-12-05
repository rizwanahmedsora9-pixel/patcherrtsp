"""Flask web interface for the ALi M3510C/G RTSP firmware patcher."""

import io
import json
import os
import posixpath

from flask import Flask, jsonify, render_template, request, send_file
from werkzeug.utils import secure_filename

from patcher import (
    FirmwareAlreadyPatched,
    FirmwarePartiallyPatched,
    FirmwareTooSmall,
    FirmwarePatchError,
)

from firmware_container import UnsupportedFirmware, process_firmware


MAX_UPLOAD_BYTES = 128 * 1024 * 1024

app = Flask(__name__)
# Include a little multipart overhead while still limiting the actual uploaded file size.
app.config["MAX_CONTENT_LENGTH"] = MAX_UPLOAD_BYTES + 1024 * 1024


@app.get("/")
def index():
    return render_template("index.html", max_upload_mb=MAX_UPLOAD_BYTES // (1024 * 1024))


@app.post("/patch")
def patch_upload():
    """Check the uploaded firmware, then return a patched download if safe."""
    upload = request.files.get("firmware")
    if upload is None or not upload.filename or not upload.filename.strip():
        return jsonify(
            status="error",
            title="Choose a firmware file",
            message="Select a firmware image before starting the patch.",
        ), 400

    try:
        firmware = upload.read()
    except OSError:
        return jsonify(
            status="error",
            title="Upload could not be read",
            message="Please choose the file again and retry.",
        ), 400

    if not firmware:
        return jsonify(
            status="error",
            title="The selected file is empty",
            message="Choose a non-empty firmware image and retry.",
        ), 400

    try:
        patched_firmware, audit = process_firmware(firmware)
    except FirmwareAlreadyPatched as exc:
        return jsonify(
            status="already_patched",
            title="Already patched",
            message=f"{exc} No output file was created.",
        ), 409
    except FirmwarePartiallyPatched as exc:
        return jsonify(
            status="partial",
            title="Patch markers do not match",
            message=f"{exc} No output file was created.",
        ), 409
    except (FirmwareTooSmall, UnsupportedFirmware) as exc:
        return jsonify(
            status="error",
            title="Unsupported or invalid firmware",
            message=str(exc),
        ), 400
    except FirmwarePatchError as exc:
        app.logger.exception("Firmware patch verification failed")
        return jsonify(
            status="error",
            title="Verification failed",
            message=str(exc),
        ), 500

    cleaned_name = secure_filename(posixpath.basename(upload.filename)) or "firmware.bin"
    stem, extension = os.path.splitext(cleaned_name)
    output_name = f"{stem or 'firmware'}_patched{extension or '.bin'}"

    response = send_file(
        io.BytesIO(patched_firmware),
        mimetype="application/octet-stream",
        as_attachment=True,
        download_name=output_name,
        max_age=0,
    )
    response.headers["X-Patch-Audit"] = json.dumps(audit, separators=(",", ":"), ensure_ascii=True)
    response.headers["X-Patch-Status"] = "success"
    response.headers["X-Output-Filename"] = output_name
    response.headers["Cache-Control"] = "no-store"
    return response


@app.errorhandler(413)
def upload_too_large(_error):
    return jsonify(
        status="error",
        title="File is too large",
        message=f"Choose a firmware file smaller than {MAX_UPLOAD_BYTES // (1024 * 1024)} MB.",
    ), 413


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5000"))
    app.run(host="0.0.0.0", port=port, debug=False)
