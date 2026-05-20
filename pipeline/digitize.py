import logging
import os
import time

import requests

WILCOM_ENDPOINT = "https://api.wilcom.com/ewa/v1/bitmapArtDesign"
SERVICE_UNAVAILABLE = (
    "The conversion service is temporarily unavailable. Please try again in a few minutes."
)
DIGITIZE_CLIENT_ERROR = (
    "The digitizing service could not process this image. Try a simpler image with fewer colors."
)


def digitize(svg_path: str, dst_path: str) -> None:
    api_key = os.environ.get("WILCOM_API_KEY")
    if not api_key:
        raise RuntimeError(SERVICE_UNAVAILABLE)

    with open(svg_path, "rb") as svg_file:
        svg_bytes = svg_file.read()

    last_error = None
    for attempt in range(2):
        if attempt > 0:
            time.sleep(5)
        try:
            _post_to_wilcom(api_key, svg_bytes, dst_path)
            return
        except RuntimeError as exc:
            last_error = exc

    if last_error is not None:
        raise last_error
    raise RuntimeError(SERVICE_UNAVAILABLE)


def _post_to_wilcom(api_key: str, svg_bytes: bytes, dst_path: str) -> None:
    try:
        response = requests.post(
            WILCOM_ENDPOINT,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "image/svg+xml",
            },
            params={
                "hoop_width": 100,
                "hoop_height": 100,
                "outputFormat": "dst",
                "maxColors": 6,
            },
            data=svg_bytes,
            timeout=90,
        )
    except requests.Timeout:
        raise RuntimeError(SERVICE_UNAVAILABLE) from None
    except requests.RequestException:
        raise RuntimeError(SERVICE_UNAVAILABLE) from None

    if response.status_code == 200:
        with open(dst_path, "wb") as dst_file:
            dst_file.write(response.content)
        logging.info(
            "Wrote DST file (%d bytes) to %s",
            len(response.content),
            os.path.basename(dst_path),
        )
        return

    logging.warning("Wilcom API returned status %s", response.status_code)
    if 400 <= response.status_code < 500:
        raise RuntimeError(DIGITIZE_CLIENT_ERROR)
    raise RuntimeError(SERVICE_UNAVAILABLE)
