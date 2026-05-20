import logging
import os


def vectorize(input_path: str, output_path: str) -> None:
    try:
        import vtracer

        vtracer.convert_image_to_svg_py(
            input_path,
            output_path,
            colormode="color",
            hierarchical="stacked",
            mode="spline",
            filter_speckle=4,
            color_precision=6,
            layer_difference=16,
            corner_threshold=60,
            length_threshold=4.0,
            max_iterations=10,
            splice_threshold=45,
            path_precision=3,
        )
        logging.info(
            "Completed vectorization for %s",
            os.path.basename(output_path),
        )
    except Exception as exc:
        raise RuntimeError(f"Vectorization failed: {exc}") from exc
