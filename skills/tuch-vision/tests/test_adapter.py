import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from docx import Document
from PIL import Image, ImageDraw
from tuch_vision.profile import init_manuscript

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "audit.py"


class AdapterTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / "project"
        init_manuscript(self.root, name="Synthetic fixture")
        self.img = self.root / "figures" / "figure_1.png"
        im = Image.new("RGB", (800, 600), "white")
        ImageDraw.Draw(im).rectangle((50, 50, 600, 400), fill="black")
        im.save(self.img)
        im.save(self.root / "screenshots" / "screen.png")
        self.doc = self.root / "book.docx"
        d = Document()
        d.add_heading("Contents", level=1)
        d.add_paragraph("Chapter 1: Alpha")
        d.add_heading("Chapter 1: Alpha", level=1)
        d.add_picture(str(self.img))
        d.add_paragraph("Figure 1.1 Diagram")
        d.save(self.doc)

    def call(self, *args):
        p = subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True,
                           text=True, timeout=30)
        return p.returncode, json.loads(p.stdout)

    def run_mode(self, mode, source=None, out="report.md", extra=()):
        args = [mode, "--project", str(self.root), "--out", out]
        if source is not None:
            args += ["--input", source]
        return self.call(*args, *extra)

    def test_doctor(self):
        code, data = self.call("doctor")
        self.assertEqual(code, 0)
        self.assertEqual(data["core_version"], "0.2.1")

    def test_figures_docx_and_immutability(self):
        before = hashlib.sha256(self.doc.read_bytes()).hexdigest()
        code, data = self.run_mode("figures", "book.docx")
        self.assertEqual(code, 0, data)
        self.assertGreater(data["units"], 0)
        self.assertEqual(before, hashlib.sha256(self.doc.read_bytes()).hexdigest())
        self.assertIn("OCR requested False", (self.root / "report.md").read_text())

    def test_figures_folder(self):
        code, data = self.run_mode("figures", "figures")
        self.assertEqual(code, 0, data)
        self.assertEqual(data["units"], 1)

    def test_screens(self):
        code, data = self.run_mode("screens", "screenshots")
        self.assertEqual(code, 0, data)
        self.assertEqual(data["units"], 1)

    def test_toc(self):
        code, data = self.run_mode("toc", "book.docx")
        self.assertEqual(code, 0, data)
        self.assertGreater(data["units"], 0)

    def test_health_no_phics(self):
        code, data = self.run_mode("health")
        self.assertEqual(code, 0, data)
        self.assertEqual(data["units"], 2)
        self.assertEqual(data["phics"], "not_executed")

    def test_existing_report(self):
        (self.root / "report.md").write_text("keep")
        code, data = self.run_mode("toc", "book.docx")
        self.assertEqual(code, 2)
        self.assertEqual((self.root / "report.md").read_text(), "keep")

    def test_outside_input(self):
        code, data = self.run_mode("toc", "../missing.docx")
        self.assertEqual(code, 2)

    def test_outside_output(self):
        code, data = self.run_mode("toc", "book.docx", "../outside.md")
        self.assertEqual(code, 2)
        self.assertFalse((self.root.parent / "outside.md").exists())

    def test_symlink(self):
        (self.root / "link.docx").symlink_to(self.doc)
        code, data = self.run_mode("toc", "link.docx")
        self.assertEqual(code, 2)

    def test_folder_symlink(self):
        (self.root / "figures" / "link.png").symlink_to(self.img)
        code, data = self.run_mode("figures", "figures")
        self.assertEqual(code, 2)

    def test_chapter_id_traversal(self):
        p = self.root / "state" / "manuscript_outline.json"
        d = json.loads(p.read_text())
        d["parts"][0]["chapters"][0]["id"] = "../../escape"
        p.write_text(json.dumps(d))
        code, data = self.run_mode("health")
        self.assertEqual(code, 2)

    def test_bad_zip(self):
        (self.root / "bad.docx").write_text("not a zip")
        code, data = self.run_mode("toc", "bad.docx")
        self.assertEqual(code, 2)

    def test_empty_folder(self):
        (self.root / "empty").mkdir()
        code, data = self.run_mode("figures", "empty")
        self.assertEqual(code, 2)

    def test_no_ocr_backend(self):
        _, doctor = self.call("doctor")
        if doctor["ocr_backends"]:
            self.skipTest("OCR backend available")
        code, data = self.run_mode("figures", "figures", extra=("--ocr",))
        self.assertEqual(code, 2)
        self.assertFalse((self.root / "report.md").exists())


if __name__ == "__main__":
    unittest.main()
