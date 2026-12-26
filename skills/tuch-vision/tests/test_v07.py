import sys,json,tempfile,subprocess,unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image,ImageDraw,ImageFont
SCRIPTS=Path(__file__).resolve().parents[1]/"scripts";sys.path.insert(0,str(SCRIPTS))
from observer import assess,load_policy,policy_digest,similarity,numbers,observe
from multipath import load_policy as load_mp
from ocr_local import probe

def row(text,conf,action):
    return {"text":text,"confidence":conf,"chars":len(text.replace(" ","")),"action":action}
class ObserverTests(unittest.TestCase):
    def test_exact_agreement(self):
        r=assess([row("Total 42",95,"original"),row("Total 42",96,"contrast")],load_policy(),load_mp())
        self.assertFalse(r["review"]);self.assertEqual(r["exact_support"],2)
    def test_numeric_disagreement(self):
        r=assess([row("Total 42",96,"original"),row("Total 43",97,"contrast")],load_policy(),load_mp())
        self.assertIn("numeric_disagreement",r["reasons"]);self.assertTrue(r["review"])
    def test_no_consensus(self):
        r=assess([row("Total 42",99,"original")],load_policy(),load_mp())
        self.assertTrue(r["review"]);self.assertIn("insufficient_exact_agreement",r["reasons"])
    def test_empty(self):
        r=assess([row("",0,"original")],load_policy(),load_mp())
        self.assertIn("empty",r["reasons"])
    def test_normalization(self):
        self.assertEqual(similarity("a\n b","a b"),1)
        self.assertEqual(numbers("Net 21.45 USD"),("21.45",))
    def test_long_comparison(self):
        self.assertIsNone(similarity("a"*5000,"b"*5000))
    def test_supported_choice(self):
        r=assess([row("Total 42",70,"original"),row("Total 43",93,"contrast"),
                  row("Total 42",80,"scale2")],load_policy(),load_mp())
        self.assertEqual(r["text"],"Total 42")
        self.assertTrue(r["review"])
    def test_policy_digest(self):
        d=json.loads((SCRIPTS.parent/"references/observer-results.json").read_text())
        self.assertEqual(policy_digest(),d["policy_sha256"])
        self.assertLessEqual(d["max_calls_v07"],4)
    def test_early_stop(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/"x.png";Image.new("L",(100,100),255).save(p)
            with patch("observer.recognize_tsv",return_value={"text":"Total 42","confidence":96,"chars":7}) as c:
                r=observe(p,"eng")
            self.assertEqual(c.call_count,2);self.assertFalse(r["review"])
    def test_non_english(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/"x.png";Image.new("L",(100,100),255).save(p)
            with patch("observer.recognize_tsv",return_value={"text":"Total 42","confidence":99,"chars":7}) as c:
                r=observe(p,"spa")
            self.assertEqual(c.call_count,1);self.assertTrue(r["review"])
    def test_conflicting_flags(self):
        with tempfile.TemporaryDirectory() as t:
            r=subprocess.run([sys.executable,str(SCRIPTS/"audit.py"),"screens","--project",t,"--input",".","--out","report.md","--ocr","--observer","--multipath"],capture_output=True)
            self.assertEqual(r.returncode,2)
    @unittest.skipUnless(probe()["available"] and "eng" in probe()["languages"],"native OCR required")
    def test_real_observer(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/"x.png";im=Image.new("L",(700,180),255)
            font=Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")
            kwargs={"font":ImageFont.truetype(str(font),40)} if font.exists() else {}
            ImageDraw.Draw(im).text((30,30),"Total 42.50 USD",fill=0,**kwargs)
            im.save(p);before=p.read_bytes()
            r=subprocess.run([sys.executable,str(SCRIPTS/"audit.py"),"screens","--project",t,"--input",".","--out","report.md","--ocr","--observer"],capture_output=True,text=True,check=True)
            d=json.loads(r.stdout);self.assertTrue(d["observer"]);self.assertLessEqual(d["route_attempts"],4)
            self.assertEqual(p.read_bytes(),before)
            self.assertIn("Observer:",(Path(t)/"report.md").read_text())
if __name__=="__main__":unittest.main()
