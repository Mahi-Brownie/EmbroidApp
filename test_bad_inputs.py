#!/usr/bin/env python3
"""Stress test /api/convert with invalid payloads."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Callable
import shutil

import requests


BASE_URL = os.environ.get("BASE_URL", "http://127.0.0.1:5000").rstrip("/")
CONVERT_URL = f"{BASE_URL}/api/convert"
HEALTH_URL = f"{BASE_URL}/health"
EXPECTED_CASES = 30
TIMEOUT_SECONDS = 30


def _is_user_friendly_error(message: str) -> bool:
    if not isinstance(message, str) or not message.strip():
        return False
    disallowed_markers = (
        "Traceback",
        ".py",
        "\\\\",
        "File \"",
        "RuntimeError",
        "ValueError",
        "TypeError",
        "KeyError",
        "Exception",
    )
    return not any(marker in message for marker in disallowed_markers)


def _assert_json_error_response(case_name: str, response: requests.Response) -> None:
    try:
        payload = response.json()
    except ValueError as exc:
        raise AssertionError(
            f"{case_name}: expected JSON response, got non-JSON with status {response.status_code}"
        ) from exc

    if payload.get("ok") is not False:
        raise AssertionError(
            f"{case_name}: expected ok=false, got {json.dumps(payload, ensure_ascii=False)}"
        )

    error_value = payload.get("error")
    if not isinstance(error_value, str) or not error_value.strip():
        raise AssertionError(f"{case_name}: missing user-friendly error string")

    if not _is_user_friendly_error(error_value):
        raise AssertionError(
            f"{case_name}: non-user-friendly error string returned: {error_value!r}"
        )


def _make_binary_file(path: Path, data: bytes) -> None:
    path.write_bytes(data)


def _make_empty_file(path: Path) -> None:
    path.write_bytes(b"")


def _make_large_file(path: Path, size_bytes: int) -> None:
    with path.open("wb") as handle:
        handle.seek(size_bytes - 1)
        handle.write(b"\0")


def _post_file(filepath: Path, content_type: str) -> requests.Response:
    with filepath.open("rb") as handle:
        return requests.post(
            CONVERT_URL,
            files={"image": (filepath.name, handle, content_type)},
            timeout=TIMEOUT_SECONDS,
        )


def _run_case(case_name: str, sender: Callable[[], requests.Response]) -> None:
    response = sender()
    _assert_json_error_response(case_name, response)
    print(f"[PASS] {case_name} -> {response.status_code}")


def main() -> int:
    cases: list[tuple[str, Callable[[], requests.Response]]] = []

    root = Path(__file__).resolve().parent / ".tmp_test_bad_inputs_cases"
    if root.exists():
        shutil.rmtree(root, ignore_errors=True)
    root.mkdir(parents=True, exist_ok=True)

    try:

        # 1-6: Corrupt PNG files
        for index in range(1, 7):
            file_path = root / f"corrupt_{index}.png"
            _make_binary_file(file_path, os.urandom(128))
            cases.append(
                (
                    f"corrupt-png-{index}",
                    lambda fp=file_path: _post_file(fp, "image/png"),
                )
            )

        # 7-16: Unsupported file types (2 each)
        wrong_types = [
            ("txt", "text/plain", b"plain text"),
            ("pdf", "application/pdf", b"%PDF-1.4 fake"),
            ("gif", "image/gif", b"GIF89a\x00\x00\x00"),
            ("bmp", "image/bmp", b"BMfake"),
            ("webp", "image/webp", b"RIFFfakeWEBP"),
        ]
        counter = 7
        for ext, mime, content in wrong_types:
            for round_idx in range(2):
                file_path = root / f"wrong_{ext}_{round_idx + 1}.{ext}"
                _make_binary_file(file_path, content)
                cases.append(
                    (
                        f"unsupported-{ext}-{round_idx + 1}",
                        lambda fp=file_path, ct=mime: _post_file(fp, ct),
                    )
                )
                counter += 1

        # 17-21: Empty files
        empty_specs = [
            ("empty_png.png", "image/png"),
            ("empty_jpg.jpg", "image/jpeg"),
            ("empty_svg.svg", "image/svg+xml"),
            ("empty_txt.txt", "text/plain"),
            ("empty_pdf.pdf", "application/pdf"),
        ]
        for filename, mime in empty_specs:
            file_path = root / filename
            _make_empty_file(file_path)
            cases.append(
                (
                    f"empty-{filename}",
                    lambda fp=file_path, ct=mime: _post_file(fp, ct),
                )
            )

        # 22-24: Missing file field
        for index in range(1, 4):
            cases.append(
                (
                    f"missing-file-field-{index}",
                    lambda: requests.post(
                        CONVERT_URL,
                        data={"note": "missing image"},
                        timeout=TIMEOUT_SECONDS,
                    ),
                )
            )

        # 25-27: Huge files > 20 MB
        huge_size = (20 * 1024 * 1024) + (1024 * 1024)
        for index in range(1, 4):
            file_path = root / f"huge_{index}.png"
            _make_large_file(file_path, huge_size)
            cases.append(
                (
                    f"huge-file-{index}",
                    lambda fp=file_path: _post_file(fp, "image/png"),
                )
            )

        # 28-30: Malformed multipart data
        for index in range(1, 4):
            cases.append(
                (
                    f"malformed-multipart-{index}",
                    lambda: requests.post(
                        CONVERT_URL,
                        data=b"--bad-boundary\r\ncontent without closing boundary",
                        headers={"Content-Type": "multipart/form-data; boundary=bad-boundary"},
                        timeout=TIMEOUT_SECONDS,
                    ),
                )
            )

        if len(cases) != EXPECTED_CASES:
            raise RuntimeError(
                f"Internal test setup error: expected {EXPECTED_CASES} cases, built {len(cases)}"
            )

        print(f"Running {len(cases)} bad-input tests against {CONVERT_URL}")
        for name, sender in cases:
            _run_case(name, sender)
    finally:
        shutil.rmtree(root, ignore_errors=True)

    health_response = requests.get(HEALTH_URL, timeout=TIMEOUT_SECONDS)
    if health_response.status_code != 200:
        raise AssertionError(f"/health returned {health_response.status_code}, expected 200")
    print("[PASS] health-check -> 200")
    print("All 30 bad-input cases passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
