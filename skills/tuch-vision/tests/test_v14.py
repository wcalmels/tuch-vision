import sys,tempfile,json,unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import pilot

def info(langs=("eng",), ready=True):
    return {"native_ocr":{"languages":langs,"available":True,"version":"test"},"core_ready":ready,"skill_version":"0.14.0","core_version":"0.2.1"}

class PilotTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        Image.new("RGB",(64,64),"white").save(self.root/"a.png")
        Image.new("RGB",(64,64),"black").save(self.root/"b.png")
        (self.root/"a.txt").write_text("secret truth",encoding="utf8")
        self.case={"id":"a","image":"a.png","truth":"a.txt","language":"eng","source_kind":"synthetic_render"}
    def manifest(self,cases=None, schema="vision-pilot-manifest/1"):
        (self.root/"manifest.json").write_text(json.dumps({"schema":schema,"cases":[self.case] if cases is None else cases}))
        return "manifest.json"
    def validate(self,cases=None):
        return pilot.validate_manifest(self.root,self.manifest(cases))
    def test_preflight(self):
        p=pilot.preflight(info());self.assertEqual(p["languages"]["spa"]["status"],"blocked");self.assertFalse(p["bilingual_environment_ready"])
    def test_core_unavailable(self):
        self.assertEqual(pilot.preflight(info(ready=False))["languages"]["eng"]["reason"],"core_unavailable")
    def test_bilingual_ready(self):
        self.assertTrue(pilot.preflight(info(("eng","spa")))["bilingual_environment_ready"])
    def test_manifest_valid(self):
        self.assertEqual(self.validate()[0]["truth"],"secret truth")
    def test_schema(self):
        with self.assertRaises(ValueError):pilot.validate_manifest(self.root,self.manifest(schema="unknown"))
    def test_duplicate_id(self):
        with self.assertRaises(ValueError):self.validate([self.case,self.case|{"image":"b.png"}])
    def test_duplicate_image(self):
        with self.assertRaises(ValueError):self.validate([self.case,self.case|{"id":"b"}])
    def test_unsupported_lang(self):
        with self.assertRaises(ValueError):self.validate([self.case|{"language":"fra"}])
    def test_traversal(self):
        with self.assertRaises((ValueError,OSError)):self.validate([self.case|{"image":"../a.png"}])
    def test_symlink(self):
        (self.root/"link.png").symlink_to(self.root/"a.png")
        with self.assertRaises(ValueError):self.validate([self.case|{"image":"link.png"}])
    def test_truth_empty(self):
        (self.root/"a.txt").write_text(" ")
        with self.assertRaises(ValueError):self.validate()
    def test_case_budget(self):
        with self.assertRaises(ValueError):self.validate([self.case]*61)
    def test_no_fallback_and_privacy(self):
        m=self.manifest([self.case,self.case|{"id":"b","image":"b.png","language":"spa"}])
        with patch.object(pilot,"recognize",return_value="secret truth") as recognize:
            result=pilot.run(self.root,m,pilot.preflight(info()))
        recognize.assert_called_once_with(self.root/"a.png","eng")
        self.assertEqual(result["cases"][1]["status"],"blocked")
        self.assertNotIn("secret truth",json.dumps(result))
        self.assertNotIn("a.png",json.dumps(result))
        self.assertEqual(result["decision"]["status"],"PILOT_BLOCKED")
    def test_synthetic_never_satisfies_gate(self):
        rows=[{"language":lang,"source_kind":"synthetic_render","status":"executed","cer":0,"wer":0,"seconds":1} for lang in pilot.LANGS for _ in range(20)]
        self.assertEqual(pilot.decision(pilot.summarize(rows),pilot.preflight(info(pilot.LANGS)))["status"],"PILOT_BLOCKED")
    def test_gate_logic_only(self):
        rows=[{"language":lang,"source_kind":"authorized_real","status":"executed","cer":0,"wer":0,"seconds":1} for lang in pilot.LANGS for _ in range(20)]
        r=pilot.decision(pilot.summarize(rows),pilot.preflight(info(pilot.LANGS)))
        self.assertEqual(r["status"],"PILOT_EVIDENCE_GATE_PASS");self.assertFalse(r["production_authorized"])
        rows[0]["cer"]=.3
        self.assertEqual(pilot.decision(pilot.summarize(rows),pilot.preflight(info(pilot.LANGS)))["status"],"PILOT_BLOCKED")
    def test_existing_output(self):
        (self.root/"out.json").write_text("keep")
        self.assertEqual(pilot.cli(["run","--project",str(self.root),"--manifest",self.manifest(),"--out","out.json"]),2)
        self.assertEqual((self.root/"out.json").read_text(),"keep")

if __name__=="__main__":unittest.main()
