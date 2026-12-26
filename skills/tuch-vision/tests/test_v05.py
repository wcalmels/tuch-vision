import json
import sys
import unittest
from unittest.mock import patch
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
import numpy as np
import tempfile
import subprocess

SCRIPTS=Path(__file__).resolve().parents[1]/"scripts"
sys.path.insert(0,str(SCRIPTS))
from adaptive import features, estimate_angle, transform, load_policy, select_action, adaptive_recognize, policy_digest, ACTIONS
from ocr_local import probe

FONT=Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")

class AdaptiveTests(unittest.TestCase):
    def image(self):
        im=Image.new("L",(650,200),255)
        if FONT.exists():
            ImageDraw.Draw(im).multiline_text((20,30),"Quality test 42\nChapter 108",font=ImageFont.truetype(str(FONT),32),fill=0)
        else:
            ImageDraw.Draw(im).multiline_text((20,30),"Quality test 42\nChapter 108",fill=0)
        return im

    def test_blank(self):
        self.assertEqual(features(Image.new("L",(80,80),255))["group"],"blank")

    def test_deskew(self):
        im=self.image().rotate(14,fillcolor=255)
        self.assertLess(abs(estimate_angle(im)+14),5)

    def test_transform_no_mutation(self):
        im=self.image()
        before=im.tobytes()
        for action in ACTIONS:
            result=transform(im,action)
            self.assertIsInstance(result,Image.Image)
            self.assertEqual(im.tobytes(),before)

    def test_scale(self):
        im=self.image()
        self.assertEqual(transform(im,"scale2").size,(im.width*2,im.height*2))

    def test_unknown_action(self):
        with self.assertRaises(ValueError):transform(self.image(),"not_known")

    def test_policy(self):
        p=load_policy()
        self.assertEqual(p["protocol"]["holdout_seed"],502)
        self.assertEqual(select_action({"group":"blank"},p),"original")
        self.assertEqual(select_action({"group":"unknown"},p),"original")

    def test_policy_hash(self):
        d=json.loads((SCRIPTS.parent/"references/adaptive-results.json").read_text())
        self.assertEqual(policy_digest(),d["policy_sha256"])

    def test_other_language_bypass(self):
        with patch("adaptive.recognize",return_value="test") as r:
            a=adaptive_recognize(Path("not-needed.png"),"spa")
        self.assertEqual(a["action"],"original")
        r.assert_called_once()

    def test_empty_fallback(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/"x.png";self.image().save(p)
            policy=load_policy();policy["rules"][features(self.image())["group"]]="contrast"
            with patch("adaptive.run_action",return_value=""),patch("adaptive.recognize",return_value="original text"):
                a=adaptive_recognize(p,"eng",policy)
            self.assertTrue(a["fallback"])
            self.assertEqual(a["text"],"original text")

    def test_adaptive_requires_ocr(self):
        with tempfile.TemporaryDirectory() as t:
            r=subprocess.run([sys.executable,str(SCRIPTS/"audit.py"),"screens","--project",t,"--input",".","--out","report.md","--adaptive"],capture_output=True,text=True)
            self.assertEqual(r.returncode,2)
            self.assertFalse((Path(t)/"report.md").exists())

    @unittest.skipUnless(probe()["available"] and "eng" in probe()["languages"],"native OCR required")
    def test_adaptive_e2e(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);p=root/"image.png";self.image().save(p)
            original=p.read_bytes()
            r=subprocess.run([sys.executable,str(SCRIPTS/"audit.py"),"screens","--project",t,"--input",".","--out","audit.md","--ocr","--adaptive"],capture_output=True,text=True,check=True)
            d=json.loads(r.stdout)
            self.assertTrue(d["adaptive"])
            self.assertEqual(sum(d["treatments"].values()),1)
            self.assertEqual(d["policy_sha256"],policy_digest())
            self.assertEqual(original,p.read_bytes())
            self.assertIn("treatment:",(root/"audit.md").read_text())

if __name__=="__main__":unittest.main()
