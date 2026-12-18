"""Timing and memory baseline on a fixed SYNTHETIC page set (docs/baseline.md). Writes nothing to the project.

  python scripts/baseline.py          # prints JSON

OCR recognition is timed only if Tesseract with mar+eng is installed; otherwise it is reported as not measured.
"""
from __future__ import annotations

import ctypes
import json
import statistics
import subprocess
import sys
import time
import tracemalloc
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import cv2  # noqa: E402
import numpy as np  # noqa: E402

from agri.tools.pdf_extractor import core, ocr, preprocess  # noqa: E402
from tests.fixtures import make_synthetic as synthetic  # noqa: E402

REPEATS = 5


def pages() -> dict[str, np.ndarray]:
    """Six 2500x1250 px pages: clean, rotated, noisy and faded variants of the synthetic sheets."""
    def gray(lines):
        return cv2.imdecode(np.frombuffer(synthetic.page_png(lines), np.uint8), cv2.IMREAD_GRAYSCALE)

    marathi, english = gray(synthetic.MARATHI_LINES), gray(synthetic.ENGLISH_LINES)
    noise = np.random.default_rng(7).normal(0, 18, marathi.shape)
    return {"marathi": marathi, "english": english,
            "rotated_3deg": preprocess._rotate(marathi, 3.0, 255),
            "rotated_minus_7deg": preprocess._rotate(english, -7.0, 255),
            "noisy": np.clip(marathi + noise, 0, 255).astype(np.uint8),
            "faded": (marathi.astype(np.float64) * 0.35 + 150).astype(np.uint8)}


def median_ms(call) -> float:
    times = []
    for _ in range(REPEATS):
        start = time.perf_counter()
        call()
        times.append((time.perf_counter() - start) * 1000)
    return round(statistics.median(times), 1)


def import_ms(statement: str) -> float:
    code = f"import time;s=time.perf_counter();{statement};print((time.perf_counter()-s)*1000)"
    runs = [float(subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True,
                                 check=True, timeout=120).stdout) for _ in range(REPEATS)]
    return round(statistics.median(runs))


def peak_working_set_mb() -> float | None:
    """Windows peak resident memory of this process (includes OpenCV buffers, unlike tracemalloc)."""
    if sys.platform != "win32":
        return None
    from ctypes import wintypes

    class Counters(ctypes.Structure):
        _fields_ = [("cb", wintypes.DWORD), ("faults", wintypes.DWORD)] + [
            (name, ctypes.c_size_t) for name in ("peak", "current", "qpp", "qp", "qpnp", "qnp", "pf", "ppf")]

    counters = Counters(cb=ctypes.sizeof(Counters))
    ctypes.windll.kernel32.GetCurrentProcess.restype = wintypes.HANDLE
    ctypes.windll.psapi.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD]
    ctypes.windll.psapi.GetProcessMemoryInfo(ctypes.windll.kernel32.GetCurrentProcess(), ctypes.byref(counters),
                                             counters.cb)
    return round(counters.peak / 1e6, 1)


def main() -> None:
    images = pages()
    result = {"import_ms": {name: import_ms(statement) for name, statement in {
        "supervisor": "import agri.orchestrator.supervisor", "cli": "import agri.cli",
        "query_agent": "import agri.agents.query_agent", "preprocess": "import agri.tools.pdf_extractor.preprocess"}.items()}}
    result["preprocess_scan_ms"] = {name: median_ms(lambda i=i: preprocess.preprocess(i, "scan", 300))
                                    for name, i in images.items()}
    result["preprocess_light_ms"] = {name: median_ms(lambda i=i: preprocess.preprocess(i, "light", 300))
                                     for name, i in images.items()}
    pdf = synthetic.text_pdf(synthetic.MARATHI_LINES)
    result["read_pages_text_layer_ms"] = median_ms(lambda: core.read_pages(pdf, ocr="never"))
    tracemalloc.start()
    for image in images.values():
        preprocess.preprocess(image, "scan", 300)
    result["preprocess_scan_peak_traced_mb"] = round(tracemalloc.get_traced_memory()[1] / 1e6, 1)
    tracemalloc.stop()
    try:
        ocr.require_languages("mar+eng")
        result["ocr_page_ms"] = {name: median_ms(lambda i=i: core._ocr_image(i, "mar+eng", 3, 300))
                                 for name, i in images.items()}
    except Exception as exc:
        result["ocr_page_ms"] = f"not measured: {exc}"
    result["peak_working_set_mb"] = peak_working_set_mb()
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
