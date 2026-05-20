import io
import logging
import os

from PIL import Image


def _image_from_bytes(data: bytes) -> Image.Image:
    buffer = io.BytesIO(data)
    image = Image.open(buffer)
    image.load()
    return image.convert("RGBA")


def _image_from_buffer(buffer: io.BytesIO) -> Image.Image:
    buffer.seek(0)
    image = Image.open(buffer)
    image.load()
    return image.convert("RGBA")


def remove_background(input_path: str, output_path: str) -> None:
    try:
        if input_path.lower().endswith(".svg"):
            image = _load_svg_as_rgba(input_path)
        else:
            image = Image.open(input_path).convert("RGBA")

        logging.info(
            "Starting background removal for %s (%dx%d)",
            os.path.basename(input_path),
            image.width,
            image.height,
        )

        from rembg import remove

        buffer = io.BytesIO()
        image.save(buffer, format="PNG")
        buffer.seek(0)
        result_bytes = remove(buffer.getvalue())
        result_image = _image_from_bytes(result_bytes)
        result_image.save(output_path, "PNG")

        logging.info(
            "Completed background removal for %s (%dx%d)",
            os.path.basename(output_path),
            result_image.width,
            result_image.height,
        )
    except Exception as exc:
        raise RuntimeError(f"Background removal failed: {exc}") from exc


def _load_svg_as_rgba(input_path: str) -> Image.Image:
    try:
        import cairosvg

        output_bytes = io.BytesIO()
        cairosvg.svg2png(url=input_path, write_to=output_bytes)
        return _image_from_buffer(output_bytes)
    except ImportError:
        logging.warning(
            "cairosvg is not available; opening SVG with Pillow for %s",
            os.path.basename(input_path),
        )
        return Image.open(input_path).convert("RGBA")
    except Exception as exc:
        logging.warning(
            "Could not rasterize SVG with cairosvg for %s: %s; falling back to Pillow",
            os.path.basename(input_path),
            exc,
        )
        return Image.open(input_path).convert("RGBA")
