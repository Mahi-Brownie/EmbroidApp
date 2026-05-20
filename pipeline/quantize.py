import logging
import os

from PIL import Image


def quantize_colors(input_path: str, output_path: str, max_colors: int = 6) -> None:
    try:
        image = Image.open(input_path).convert("RGBA")
        quantized = (
            image.convert("RGB")
            .quantize(colors=max_colors, method=Image.Quantize.MEDIANCUT)
            .convert("RGBA")
        )
        quantized.save(output_path, "PNG")
        logging.info(
            "Completed color quantization for %s with up to %d colors",
            os.path.basename(output_path),
            max_colors,
        )
    except Exception as exc:
        raise RuntimeError(f"Color quantization failed: {exc}") from exc
