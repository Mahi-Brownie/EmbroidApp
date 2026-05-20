from dotenv import load_dotenv

load_dotenv()

import logging
import os
import threading
import time
import uuid
from datetime import datetime

from flask import Flask, jsonify, render_template, request, send_file
from werkzeug.utils import secure_filename

from pipeline.digitize import digitize
from pipeline.quantize import quantize_colors
from pipeline.remove_bg import remove_background
from pipeline.vectorize import vectorize

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)-8s %(message)s",
    datefmt="%H:%M:%S",
)

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 20 * 1024 * 1024

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
UPLOAD_FOLDER = os.path.join(BASE_DIR, "uploads")
OUTPUT_FOLDER = os.path.join(BASE_DIR, "outputs")
TEMP_FILE_TTL = 3600
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
os.makedirs(OUTPUT_FOLDER, exist_ok=True)

ALLOWED_EXTENSIONS = {"jpg", "jpeg", "png", "svg"}
EXTENSION_MIMETYPES = {
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "png": "image/png",
    "svg": "image/svg+xml",
}


class PipelineError(Exception):
    pass


EMBROIDERY_CREATE_ERROR = (
    "We couldn't create the embroidery file from your design. Please try again in a moment."
)


def allowed_file(filename, mimetype):
    if "." not in filename:
        return False
    ext = filename.rsplit(".", 1)[1].lower()
    if ext not in ALLOWED_EXTENSIONS:
        return False
    return mimetype == EXTENSION_MIMETYPES[ext]


def user_error(message, code=400):
    return jsonify({"ok": False, "error": message}), code


def _cleanup(paths, delay):
    time.sleep(delay)
    for path in paths:
        try:
            if path and os.path.isfile(path):
                os.remove(path)
                logging.info("Cleaned up %s", path)
        except OSError as exc:
            logging.warning("Could not remove %s: %s", path, exc)


def schedule_cleanup(paths, delay=None):
    if delay is None:
        delay = TEMP_FILE_TTL
    existing = [p for p in paths if p and os.path.isfile(p)]
    if not existing:
        return
    thread = threading.Thread(target=_cleanup, args=(existing, delay), daemon=True)
    thread.start()


def _pipeline_artifact_paths(upload_path, cleaned_path, quantized_path, svg_path, dst_path):
    return [upload_path, cleaned_path, quantized_path, svg_path, dst_path]


def run_pipeline(upload_path: str, job_id: str):
    cleaned_path = os.path.join(OUTPUT_FOLDER, f"{job_id}_cleaned.png")
    quantized_path = os.path.join(OUTPUT_FOLDER, f"{job_id}_quantized.png")
    svg_path = os.path.join(OUTPUT_FOLDER, f"{job_id}_vector.svg")
    dst_path = os.path.join(OUTPUT_FOLDER, f"{job_id}.dst")
    artifact_paths = _pipeline_artifact_paths(
        upload_path, cleaned_path, quantized_path, svg_path, dst_path
    )

    try:
        try:
            remove_background(upload_path, cleaned_path)
        except RuntimeError as exc:
            raise PipelineError(
                "We couldn't clean up the background of your image. Try a photo with a clear, solid background."
            ) from exc

        try:
            quantize_colors(cleaned_path, quantized_path, max_colors=6)
        except RuntimeError as exc:
            raise PipelineError(
                "We couldn't simplify the colours in your image. Try an image with fewer, bolder colours."
            ) from exc

        try:
            vectorize(quantized_path, svg_path)
        except RuntimeError as exc:
            raise PipelineError(
                "We couldn't convert your image to a vector format. Try a simpler image with clear shapes and bold colours."
            ) from exc

        try:
            digitize(svg_path, dst_path)
        except RuntimeError as exc:
            raise PipelineError(EMBROIDERY_CREATE_ERROR) from exc
        except Exception as exc:
            raise PipelineError(EMBROIDERY_CREATE_ERROR) from exc

        if not os.path.isfile(dst_path):
            raise PipelineError(EMBROIDERY_CREATE_ERROR)

        intermediate_paths = [cleaned_path, quantized_path, svg_path]
        return dst_path, intermediate_paths
    finally:
        schedule_cleanup(artifact_paths)


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/health")
def health():
    return jsonify({"ok": True, "status": "healthy"}), 200


# TODO Phase 2: Add CSRF token or session-based upload token to prevent replay attacks on convert endpoint.
@app.route("/api/convert", methods=["POST"])
def convert():
    if "image" not in request.files:
        return user_error("No file was attached. Please choose an image first.")

    file = request.files["image"]
    if not file.filename:
        return user_error("No file was selected. Please choose an image.")

    if not allowed_file(file.filename, file.mimetype):
        return user_error(
            "That file type isn't supported. Please upload a JPG, PNG, or SVG."
        )

    job_id = str(uuid.uuid4())
    ext = file.filename.rsplit(".", 1)[1].lower()
    filename = f"{job_id}.{ext}"
    upload_path = os.path.join(UPLOAD_FOLDER, filename)
    file.save(upload_path)

    if not os.path.isfile(upload_path) or os.path.getsize(upload_path) == 0:
        try:
            if os.path.isfile(upload_path):
                os.remove(upload_path)
        except OSError:
            pass
        return user_error("That image appears to be empty. Please try a different file.")

    logging.info("Uploaded %s (%s)", filename, file.mimetype)

    try:
        dst_path, intermediate_paths = run_pipeline(upload_path, job_id)
    except PipelineError as exc:
        return user_error(str(exc))
    except Exception as exc:
        logging.exception(exc)
        return user_error(
            "Something went wrong while converting your image. Please try again, or try a different image."
        )

    dst_filename = f"{job_id}.dst"
    download_name = f"embroidery_design_{datetime.now().strftime('%Y%m%d')}.dst"

    return jsonify(
        {
            "ok": True,
            "job_id": job_id,
            "preview_url": "/api/preview/" + filename,
            "download_url": "/api/download/" + dst_filename,
            "filename": download_name,
        }
    ), 200


@app.route("/api/download/<path:filename>")
def download(filename):
    safe_name = secure_filename(filename)
    if not safe_name:
        return user_error("Invalid filename.", 400)

    filepath = os.path.abspath(os.path.join(OUTPUT_FOLDER, safe_name))
    output_root = os.path.abspath(OUTPUT_FOLDER)
    if not filepath.startswith(output_root + os.sep) and filepath != output_root:
        return user_error("Invalid filename.", 400)

    if not os.path.isfile(filepath):
        return user_error("This file has expired or could not be found.", 404)

    download_name = f"embroidery_design_{datetime.now().strftime('%Y%m%d')}.dst"
    return send_file(
        filepath,
        mimetype="application/octet-stream",
        as_attachment=True,
        download_name=download_name,
    )


@app.route("/api/preview/<path:filename>")
def preview(filename):
    safe_name = secure_filename(filename)
    if not safe_name:
        return user_error("Invalid filename.", 400)

    filepath = os.path.abspath(os.path.join(UPLOAD_FOLDER, safe_name))
    upload_root = os.path.abspath(UPLOAD_FOLDER)
    if not filepath.startswith(upload_root + os.sep) and filepath != upload_root:
        return user_error("Invalid filename.", 400)

    if not os.path.isfile(filepath):
        return user_error("Preview not found.", 404)

    ext = safe_name.rsplit(".", 1)[1].lower() if "." in safe_name else ""
    mimetype = EXTENSION_MIMETYPES.get(ext, "application/octet-stream")
    return send_file(filepath, mimetype=mimetype)


@app.errorhandler(413)
def request_entity_too_large(e):
    return user_error(
        "That image is too large. Please use an image under 20 MB.", 413
    )


@app.errorhandler(404)
def not_found(e):
    return jsonify({"ok": False, "error": "Page not found."}), 404


@app.errorhandler(500)
def server_error(e):
    return jsonify({"ok": False, "error": "Something went wrong on our end. Please try again."}), 500


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    debug = os.environ.get("FLASK_DEBUG", "false").lower() in ("1", "true", "yes")
    app.run(host="0.0.0.0", port=port, debug=debug)
