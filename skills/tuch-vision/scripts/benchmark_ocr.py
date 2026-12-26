"""Run reproducible synthetic OCR benchmark with caller-provided TrueType font."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import tempfile
from PIL import Image, ImageDraw, ImageFont, ImageFilter
from ocr_local import probe, recognize, error_rates

CASES = [
    ("clean_large", "TUCH Vision\nPressure 42 kPa", 42, 0, 0, 0, 255),
    ("clean_small", "Chapter 3\nFigure 7.2", 23, 0, 0, 0, 255),
    ("numeric", "Alpha 0.618\nMass 12.50 kg", 32, 0, 0, 0, 255),
    ("low_contrast", "Quality audit\nSample 18", 32, 0, 0, 145, 210),
    ("rotated", "Document check\nBatch 204", 32, 3, 0, 0, 255),
    ("blur", "Screen review\nStatus pending", 30, 0, 1.2, 0, 255),
    ("tiny_text", "Figure 12.4\nValue 0.003", 11, 0, 0, 0, 255),
    ("strong_rotation", "Audit sequence\nPage 108", 28, 17, 0, 0, 255),
    ("strong_blur", "Pressure 93.6 kPa\nReference 11", 18, 0, 2.8, 0, 255),
    ("faint_text", "Manuscript review\nStatus approved", 19, 0, 1.4, 190, 205),
]


def run(font_path):
    backend = probe()
    if not backend["available"] or "eng" not in backend["languages"]:
        raise RuntimeError("Tesseract English required")
    rows = []
    with tempfile.TemporaryDirectory(prefix="tuch-ocr-benchmark-") as tmp:
        for name, expected, size, angle, blur, fg, bg in CASES:
            im = Image.new("L", (720, 210), bg)
            ImageDraw.Draw(im).multiline_text((28, 28), expected,
                font=ImageFont.truetype(str(font_path), size), fill=fg, spacing=12)
            if angle:
                im = im.rotate(angle, resample=Image.Resampling.BICUBIC, fillcolor=bg)
            if blur:
                im = im.filter(ImageFilter.GaussianBlur(blur))
            p = Path(tmp) / (name + ".png")
            im.save(p)
            actual = recognize(p, "eng")
            rows.append({"case": name, "expected": expected, "actual": actual,
                         **error_rates(expected, actual)})
    return {"backend": backend["version"], "font": Path(font_path).name,
            "cases": rows, "mean_cer": sum(r["cer"] for r in rows)/len(rows),
            "mean_wer": sum(r["wer"] for r in rows)/len(rows),
            "scope": "synthetic ten-case English benchmark; not a real-world accuracy estimate"}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--font", required=True)
    p.add_argument("--out", required=True)
    a = p.parse_args()
    with Path(a.out).open("x", encoding="utf-8") as out:
        json.dump(run(a.font), out, indent=2, ensure_ascii=False)
