"""Image preprocessing for Devanagari (and Latin) scans before OCR.

Every step is a pure function on a grayscale uint8 array (black text on white).
No erosion anywhere: it would break the shirorekha, the Devanagari headline bar.
"""
from __future__ import annotations

from typing import Any

import cv2
import numpy as np

TARGET_DPI = 300
MAX_UPSCALE = 4.0
SCREEN_DPI = 96     # cameras and screenshots write 72 or 96 regardless of the real resolution
MAX_PIXELS = 40_000_000          # larger images are scaled down before processing
TARGET_TEXT_HEIGHT = 30          # px, median component height used when the DPI is unknown

PRESETS: dict[str, dict[str, Any]] = {
    "none": {},
    "light": {"denoise": "median", "deskew": True, "binarise": "otsu"},
    "scan": {"denoise": "nlm", "deskew": True, "binarise": "sauvola", "close": True},
}


def to_gray(image) -> np.ndarray:
    """A PIL image (any mode) or array -> grayscale uint8, transparency flattened onto white."""
    if hasattr(image, "convert"):
        if image.mode in ("RGBA", "LA", "PA") or "transparency" in getattr(image, "info", {}):
            from PIL import Image
            rgba = image.convert("RGBA")
            image = Image.alpha_composite(Image.new("RGBA", rgba.size, "white"), rgba)
        return np.asarray(image.convert("L"), dtype=np.uint8).copy()
    array = np.asarray(image)
    if array.ndim == 3:
        array = cv2.cvtColor(array, cv2.COLOR_RGB2GRAY)
    return array.astype(np.uint8)


def _resize(gray: np.ndarray, factor: float) -> np.ndarray:
    size = (max(1, round(gray.shape[1] * factor)), max(1, round(gray.shape[0] * factor)))
    return cv2.resize(gray, size, interpolation=cv2.INTER_CUBIC if factor > 1 else cv2.INTER_AREA)


def _ink(gray: np.ndarray) -> np.ndarray:
    """Binary mask with text = 255."""
    return cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV | cv2.THRESH_OTSU)[1]


def text_height(gray: np.ndarray) -> float | None:
    """Median height of the connected dark components (roughly a word or character)."""
    count, _, stats, _ = cv2.connectedComponentsWithStats(_ink(gray), connectivity=8)
    heights = [h for x, y, w, h, area in stats[1:count] if area >= 8 and 3 <= h <= gray.shape[0] * 0.2]
    return float(np.median(heights)) if len(heights) >= 5 else None


def scale_factor(gray: np.ndarray, source_dpi: float | None = None) -> float:
    """How much to resize so the image behaves like a 300 dpi scan."""
    factor = 1.0
    if source_dpi and source_dpi > SCREEN_DPI:
        factor = TARGET_DPI / source_dpi
    else:
        height = text_height(gray)
        if height and height < TARGET_TEXT_HEIGHT * 0.8:
            factor = TARGET_TEXT_HEIGHT / height
    factor = min(factor, MAX_UPSCALE)
    if gray.size * factor * factor > MAX_PIXELS:
        factor = (MAX_PIXELS / gray.size) ** 0.5
    return factor


def rescale_to_dpi(gray: np.ndarray, source_dpi: float | None = None) -> np.ndarray:
    factor = scale_factor(gray, source_dpi)
    return gray if abs(factor - 1) < 0.05 else _resize(gray, factor)


def denoise(gray: np.ndarray, method: str = "median") -> np.ndarray:
    if method == "median":
        return cv2.medianBlur(gray, 3)
    if method == "nlm":
        return cv2.fastNlMeansDenoising(gray, None, h=10, templateWindowSize=7, searchWindowSize=21)
    raise ValueError(f"Unknown denoise method: {method}")


def _rotate(image: np.ndarray, angle: float, border: int) -> np.ndarray:
    height, width = image.shape[:2]
    matrix = cv2.getRotationMatrix2D((width / 2, height / 2), angle, 1.0)
    cos, sin = abs(matrix[0, 0]), abs(matrix[0, 1])
    new_width, new_height = int(height * sin + width * cos), int(height * cos + width * sin)
    matrix[0, 2] += (new_width - width) / 2
    matrix[1, 2] += (new_height - height) / 2
    return cv2.warpAffine(image, matrix, (new_width, new_height), flags=cv2.INTER_LINEAR, borderValue=border)


def estimate_skew(gray: np.ndarray, limit: float = 15.0, step: float = 0.5) -> float:
    """Rotation (degrees, counter-clockwise) that makes the text lines horizontal.

    Projection profile: the row sums are sharpest when lines (and headline bars) are level.
    """
    small = gray if max(gray.shape) <= 1000 else _resize(gray, 1000 / max(gray.shape))
    ink = _ink(small)
    if not 0 < np.count_nonzero(ink) < ink.size * 0.5:     # blank or mostly black: nothing to measure
        return 0.0

    def sharpness(angle: float) -> float:
        rows = _rotate(ink, angle, 0).sum(axis=1, dtype=np.float64)
        return float(np.sum(np.diff(rows) ** 2))

    angles = np.arange(-limit, limit + step / 2, step)
    best = max(angles, key=sharpness)
    return float(best) if sharpness(best) > sharpness(0.0) * 1.02 else 0.0


def deskew(gray: np.ndarray) -> np.ndarray:
    angle = estimate_skew(gray)
    return gray if angle == 0 else _rotate(gray, angle, 255)


def sauvola(gray: np.ndarray, window: int = 41, k: float = 0.2) -> np.ndarray:
    """Adaptive threshold that copes with uneven lighting on scans."""
    window = max(3, window | 1)
    size, border = (window, window), cv2.BORDER_REPLICATE
    gray = gray if gray.dtype == np.uint8 else gray.astype(np.float64)
    # Local mean and mean of squares straight from the 8-bit image, then in place: same result as the
    # float64 formula mean * (1 + k * (std / 128 - 1)) with about half the memory (large-format scans).
    mean = np.asarray(cv2.boxFilter(gray, cv2.CV_64F, size, borderType=border), dtype=np.float64)
    threshold = np.asarray(cv2.sqrBoxFilter(gray, cv2.CV_64F, size, borderType=border), dtype=np.float64)
    threshold -= mean * mean
    np.clip(threshold, 0, None, out=threshold)
    np.sqrt(threshold, out=threshold)           # local standard deviation
    threshold /= 128
    threshold -= 1
    threshold *= k
    threshold += 1
    threshold *= mean
    return np.where(gray > threshold, 255, 0).astype(np.uint8)


def otsu(gray: np.ndarray) -> np.ndarray:
    return cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY | cv2.THRESH_OTSU)[1]


def close_horizontal(binary: np.ndarray, width: int = 3) -> np.ndarray:
    """Reconnect one-pixel breaks in horizontal strokes (the shirorekha); never removes ink."""
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (width, 1))
    return 255 - cv2.morphologyEx(255 - binary, cv2.MORPH_CLOSE, kernel)


def preprocess(image, preset: str = "scan", source_dpi: float | None = None) -> np.ndarray:
    """Run one preset. source_dpi=300 for rendered PDF pages; None when unknown."""
    if preset not in PRESETS:
        raise ValueError(f"Unknown preprocessing preset {preset!r}; choose from {sorted(PRESETS)}")
    steps = PRESETS[preset]
    gray = to_gray(image)
    if preset == "none" or gray.size == 0 or int(gray.min()) == int(gray.max()):
        return gray
    gray = rescale_to_dpi(gray, source_dpi)
    if steps.get("denoise"):
        gray = denoise(gray, steps["denoise"])
    if steps.get("deskew"):
        gray = deskew(gray)
    if steps.get("binarise") == "sauvola":
        gray = sauvola(gray)
    elif steps.get("binarise") == "otsu":
        gray = otsu(gray)
    if steps.get("close"):
        gray = close_horizontal(gray)
    return gray
