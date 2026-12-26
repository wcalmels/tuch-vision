import json,sys,tempfile,unittest,subprocess
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont
from unittest.mock import patch

SCRIPTS=Path(__file__).resolve().parents[1]/"scripts"
sys.path.insert(0,str(SCRIPTS))
from multipath import parse_tsv,choose,load_policy,policy_digest,route_image,multipath_recognize
from ocr_local import probe

HEADER="level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext\n"
class MultipathTests(unittest.TestCase):
    def test_tsv_weighting(self):
        d=parse_tsv(HEADER+"5\t1\t1\t1\t1\t1\t0\t0\t1\t1\t80\tab\n5\t1\t1\t1\t2\t1\t0\t0\t1\t1\t100\tx\n")
        self.assertEqual(d["text"],"ab\nx");self.assertAlmostEqual(d["confidence"],260/3)
    def test_ignore_invalid(self):
        d=parse_tsv(HEADER+"5\t1\t1\t1\t1\t1\t0\t0\t1\t1\tnan\tbad\n")
        self.assertEqual(d["chars"],0)
    def test_coverage_gate(self):
        p=load_policy();o={"text":"correct data","chars":11,"confidence":70}
        c={"text":"data","chars":4,"confidence":99}
        self.assertIs(choose(o,[c],p),o)
    def test_gain_gate(self):
        p=load_policy();o={"text":"text","chars":4,"confidence":80}
        self.assertIs(choose(o,[{"text":"text","chars":4,"confidence":87}],p),o)
    def test_recovery(self):
        p=load_policy();o={"text":"","chars":0,"confidence":0}
        c={"text":"valid","chars":5,"confidence":70}
        self.assertIs(choose(o,[c],p),c)
    def test_policy_digest(self):
        d=json.loads((SCRIPTS.parent/"references/multipath-results.json").read_text())
        self.assertEqual(d["policy_sha256"],policy_digest())
        self.assertLessEqual(d["max_attempts"],4)
    def test_bounded_paths(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/"p.png";Image.new("L",(100,100),255).save(p)
            with patch("multipath.recognize_tsv",return_value={"text":"abcde","chars":5,"confidence":40}) as call:
                r=multipath_recognize(p,"eng")
            self.assertLessEqual(call.call_count,4);self.assertEqual(r["action"],"original")
    def test_other_language(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/"p.png";Image.new("L",(100,100),255).save(p)
            with patch("multipath.recognize_tsv",return_value={"text":"abcde","chars":5,"confidence":40}) as call:
                r=multipath_recognize(p,"spa")
            self.assertEqual(call.call_count,1);self.assertEqual(r["action"],"original")
    def test_route_nonmutating(self):
        im=Image.new("L",(80,80),255);before=im.tobytes()
        self.assertEqual(route_image(im,"contrast_scale2",{"angle":0}).size,(160,160))
        self.assertEqual(im.tobytes(),before)
    def test_mutually_exclusive(self):
        with tempfile.TemporaryDirectory() as t:
            r=subprocess.run([sys.executable,str(SCRIPTS/"audit.py"),"screens","--project",t,"--input",".","--out","report.md","--ocr","--adaptive","--multipath"],capture_output=True,text=True)
            self.assertEqual(r.returncode,2)
    @unittest.skipUnless(probe()["available"] and "eng" in probe()["languages"],"Tesseract required")
    def test_real_multipath(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/"p.png";im=Image.new("RGB",(700,180),"white")
            f=Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")
            if f.exists():ImageDraw.Draw(im).text((30,30),"TUCH Vision 42",font=ImageFont.truetype(str(f),40),fill="black")
            else:ImageDraw.Draw(im).text((30,30),"TUCH Vision 42",fill="black")
            im.save(p);before=p.read_bytes()
            r=subprocess.run([sys.executable,str(SCRIPTS/"audit.py"),"screens","--project",t,"--input",".","--out","audit.md","--ocr","--multipath"],capture_output=True,text=True,check=True)
            d=json.loads(r.stdout);self.assertTrue(d["multipath"]);self.assertLessEqual(d["route_attempts"],4)
            self.assertEqual(p.read_bytes(),before)
            self.assertIn("Confidence is a routing heuristic",(Path(t)/"audit.md").read_text())
if __name__=="__main__":unittest.main()
