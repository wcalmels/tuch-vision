import copy, json, tempfile, unittest, sys, hashlib
from pathlib import Path
from unittest.mock import patch
from PIL import Image, ImageDraw
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import strategy,evolve
from engines import digest

REG=Path(__file__).resolve().parents[1]/"references/strategy-registry.json"
class EvolutionTests(unittest.TestCase):
    def test_visible_lines_omitted(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"x.png";im=Image.new("L",(400,180),245);dr=ImageDraw.Draw(im)
            for y in (25,90):
                for x in range(30,160,13):dr.rectangle((x,y,x+5,y+9),fill=0)
            im.save(p)
            r=strategy.coverage(p,"line one")
            self.assertEqual(r["ink_bands"],2);self.assertTrue(r["suggest_review"])
            self.assertFalse(strategy.coverage(p,"one\ntwo")["suggest_review"])
    def test_dark_background_abstain(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"x.png";Image.new("L",(400,180),0).save(p)
            self.assertEqual(strategy.coverage(p,"")["status"],"not_applicable")
    def test_blank_registry(self):
        self.assertIsNone(evolve.verify_registry(evolve.blank()))
    def test_actual_registry(self):
        r=json.loads(REG.read_text());self.assertEqual(len(r["records"]),1);self.assertEqual(evolve.verify_registry(r),r["records"][0]["record_sha256"])
        self.assertFalse(r["records"][0]["result"]["production_authorized"])
    def test_duplicate_result(self):
        r=json.loads(REG.read_text())
        with self.assertRaises(ValueError):evolve.append(r,r["records"][0]["result"])
    def test_tampered_chain(self):
        r=json.loads(REG.read_text());r["records"][0]["previous_sha256"]="bad"
        with self.assertRaises(ValueError):evolve.verify_registry(r)
    def test_modified_digest(self):
        r=json.loads(REG.read_text())["records"][0]["result"];r["evidence"]["backend"]="changed"
        with self.assertRaises(ValueError):evolve.check_result(r)
    def test_modified_summary(self):
        r=json.loads(REG.read_text())["records"][0]["result"];r["evidence"]["summaries"]["heldout"]["new_errors"]=99
        with self.assertRaises(ValueError):evolve.check_result(r)
    def test_modified_ground_truth(self):
        r=json.loads(REG.read_text())["records"][0]["result"];r["evidence"]["splits"]["heldout"][0]["ground_truth"]="different"
        with self.assertRaises(ValueError):evolve.check_result(r)
    def test_unauthorized_promotion(self):
        r=json.loads(REG.read_text())["records"][0]["result"];r["production_authorized"]=True
        with self.assertRaises(ValueError):evolve.check_result(r)
    def test_gate_requires_both_splits(self):
        good={"new_errors":2,"new_false_positives":0}; bad={"new_errors":1,"new_false_positives":0};ex={"status":"executed"}
        self.assertEqual(evolve.decision({"development":good,"heldout":bad},ex,ex),"REJECTED_BY_GATE")
        self.assertEqual(evolve.decision({"development":good,"heldout":good},ex,ex),"SYNTHETIC_GATE_PASS")
        self.assertEqual(evolve.decision({"development":good,"heldout":good},ex,{"status":"unavailable"}),"INCONCLUSIVE_ENGINE_UNAVAILABLE")
    def test_no_review_clearance(self):
        r=json.loads(REG.read_text())["records"][0]["result"]["evidence"]["splits"]["heldout"]
        r[0]["baseline_review"]=True;r[0]["challenger_review"]=False
        with self.assertRaises(ValueError):evolve.summarize(r)
    def test_shadow_never_changes_observer(self):
        import ocr_local
        from types import SimpleNamespace
        baseline={"text":"one","review":False,"reasons":[]}
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"img.png";Image.new("L",(100,100),255).save(path)
            u=SimpleNamespace(kind="image",image_path=path,figure_id="x")
            with patch("observer.observe",return_value=baseline.copy()),patch("strategy.coverage",return_value={"status":"evaluated","ink_bands":2,"ocr_lines":1,"suggest_review":True}):
                result=ocr_local.audit_units([u],"eng",observer=True,coverage_shadow=True)[0]
            self.assertFalse(result["review"]);self.assertTrue(result["coverage_shadow"]["suggest_review"])
            self.assertEqual(result["text"],"one")
