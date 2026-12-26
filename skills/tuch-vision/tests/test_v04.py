import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from PIL import Image, ImageDraw, ImageFont

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
from ocr_local import error_rates, probe, recognize
from render_report import render

FONT = os.environ.get("TUCH_TEST_FONT", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")


class V04Tests(unittest.TestCase):
    def test_exact_metrics(self):
        self.assertEqual(error_rates("a b", "a\nb")["cer"], 0)
        self.assertEqual(error_rates("a b", "a c")["wer"], .5)

    def test_nonempty_reference(self):
        with self.assertRaises(ValueError):
            error_rates("", "")

    def test_probe_contract(self):
        self.assertIn("languages", probe())

    def test_render_escape(self):
        raw = "# Report\n<script>alert(1)</script>\n| column |\n|---|\n| <img src=x> |\n    <iframe>\n"
        h = render(raw)
        self.assertIn("&lt;script&gt;", h)
        self.assertNotIn("<script>", h)
        self.assertIn("&lt;img src=x&gt;", h)
        self.assertIn("<table>", h)
        self.assertIn("Content-Security-Policy", h)

    def test_render_refuses_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/"report.md").write_text("# Report")
            (root/"report.html").write_text("keep")
            r = subprocess.run([sys.executable, str(SCRIPTS/"render_report.py"), "--project", tmp, "--input", "report.md", "--out", "report.html"], capture_output=True)
            self.assertNotEqual(r.returncode, 0)
            self.assertEqual((root/"report.html").read_text(), "keep")

    def test_install_plan_no_write(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"env"
            result = subprocess.run([sys.executable, str(SCRIPTS/"bootstrap.py"), "--venv", str(path)], capture_output=True, text=True, check=True)
            self.assertFalse(json.loads(result.stdout)["applied"])
            self.assertFalse(path.exists())

    def test_install_refuses_existing(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = subprocess.run([sys.executable, str(SCRIPTS/"bootstrap.py"), "--venv", tmp], capture_output=True)
            self.assertNotEqual(result.returncode, 0)

    @unittest.skipUnless(probe()["available"] and "eng" in probe()["languages"] and Path(FONT).is_file(), "needs local Tesseract and fixture font")
    def test_end_to_end_ocr(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            im = Image.new("RGB", (700, 180), "white")
            ImageDraw.Draw(im).text((25, 30), "TUCH Vision 42", font=ImageFont.truetype(FONT, 48), fill="black")
            im.save(root/"scan.png")
            self.assertIn("TUCH Vision 42", recognize(root/"scan.png", "eng"))
            r = subprocess.run([sys.executable, str(SCRIPTS/"audit.py"), "screens", "--project", tmp, "--input", ".", "--out", "audit.md", "--ocr"], capture_output=True, text=True, check=True)
            data = json.loads(r.stdout)
            self.assertEqual(data["ocr_counts"]["recognized"], 1)
            self.assertIn("TUCH Vision 42", (root/"audit.md").read_text())
            subprocess.run([sys.executable, str(SCRIPTS/"render_report.py"), "--project", tmp, "--input", "audit.md", "--out", "audit.html"], check=True)
            self.assertIn("TUCH Vision 42", (root/"audit.html").read_text())


if __name__ == "__main__":
    unittest.main()
