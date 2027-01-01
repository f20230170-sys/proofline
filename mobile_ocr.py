"""Isolated, CPU-only PP-OCRv4 mobile via the bundled RapidOCR ONNX exports.

One bounded grayscale page on stdin. No open files or server-side credentials.
"""

import json
import sys
from importlib.metadata import version


def main():
    import cv2
    import numpy as np
    from rapidocr_onnxruntime import RapidOCR

    if version("rapidocr-onnxruntime") != "1.4.4" or version("onnxruntime") != "1.24.4":
        raise ValueError("Unexpected OCR runtime")
    cv2.setNumThreads(1)
    frame = np.frombuffer(sys.stdin.buffer.read(24000001), dtype=np.uint8)
    if frame.size > 24000000:
        raise ValueError("Oversized scan")
    image = cv2.imdecode(frame, cv2.IMREAD_GRAYSCALE)
    if image is None or image.size > 19000000:
        raise ValueError("Invalid scan")
    engine = RapidOCR(intra_op_num_threads=2, inter_op_num_threads=1)
    result, _ = engine(image, use_cls=False)
    print(json.dumps((result or [])[:1001], allow_nan=False))


if __name__ == "__main__":
    main()
