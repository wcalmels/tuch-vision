import copy,json,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image,ImageDraw
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import recovery,benchmark_recovery as br,evolve
ROOT=Path(__file__).resolve().parents[1]
REG=ROOT/"references/recovery-registry.json"

class RecoveryTests(unittest.TestCase):
    def test_unique_insertion(self):
        self.assertEqual(recovery.merge("Total  42",["Ref 1","Total 42"]),"Ref 1\nTotal  42")
    def test_reject_changed_original(self):
        self.assertIsNone(recovery.merge("Total 42",["Ref 1","Total 43"]))
    def test_no_ambiguous_duplicate(self):
        self.assertIsNone(recovery.merge("same",["same","same"]))
    def test_empty_original(self):
        self.assertIsNone(recovery.merge("",["new"]))
    def test_reject_multiple_insertions(self):
        self.assertIsNone(recovery.merge("x",["a","x","b"]))
    def test_language_abstention(self):
        self.assertEqual(recovery.recover("not-opened","spa",{"text":"hola"})["extra_calls"],0)
    def test_low_confidence_abstain(self):
        from unittest.mock import Mock
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"x.png";Image.new("L",(200,100),255).save(p)
            with patch("recovery.coverage",return_value={"status":"evaluated","ink_bands":2,"ocr_lines":1}),patch("recovery.layout",return_value=(Image.new("L",(200,100),255),[(2,2,50,20),(2,30,50,50)],255)),patch("recovery.recognize_tsv",return_value={"text":"weak","confidence":60}):
                r=recovery.recover(p,"eng",{"text":"weak"})
            self.assertEqual(r["status"],"abstained");self.assertEqual(r["extra_calls"],1);self.assertIsNone(r["suggested_text"])
    def test_disagreement_abstain(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"x.png";Image.new("L",(200,100),255).save(p)
            with patch("recovery.coverage",return_value={"status":"evaluated","ink_bands":2,"ocr_lines":1}),patch("recovery.layout",return_value=(Image.new("L",(200,100),255),[(2,2,50,20),(2,30,50,50)],255)),patch("recovery.recognize_tsv",side_effect=[{"text":"A","confidence":90},{"text":"B","confidence":90}]):
                r=recovery.recover(p,"eng",{"text":"original"})
            self.assertEqual(r["reason"],"band_disagreement");self.assertEqual(r["extra_calls"],2)
    def test_registry_lineage_and_original(self):
        reg=json.loads(REG.read_text());prior=json.loads((ROOT/"references/strategy-registry.json").read_text())
        self.assertEqual(reg["records"][:1],prior["records"])
        self.assertEqual(len(reg["records"]),2);self.assertEqual(evolve.verify_registry(reg),reg["records"][-1]["record_sha256"])
    def test_trace_tamper(self):
        r=json.loads(REG.read_text())["records"][1]["result"]
        row=next(x for x in r["evidence"]["splits"]["heldout"] if x["recovery"]["status"]=="suggested")
        row["recovery"]["trace"][0]["text"]="fabrication"
        with self.assertRaises(ValueError):br.check_result(r)
    def test_call_budget(self):
        r=json.loads(REG.read_text())["records"][1]["result"]
        r["evidence"]["splits"]["heldout"][0]["recovery"]["extra_calls"]=7
        with self.assertRaises(ValueError):br.check_result(r)
    def test_promotion_denied(self):
        r=json.loads(REG.read_text())["records"][1]["result"];r["production_authorized"]=True
        with self.assertRaises(ValueError):br.check_result(r)
    def test_missing_parent(self):
        r=json.loads(REG.read_text())["records"][1]["result"]
        with self.assertRaises(ValueError):evolve.append(evolve.blank(),r)
    def test_regression_gate(self):
        ex={"status":"executed"};good={"improved":2,"worsened":0};bad={"improved":7,"worsened":1}
        self.assertEqual(br.decision({"development":good,"heldout":bad},ex,ex),"REJECTED_BY_GATE")
        self.assertEqual(br.decision({"development":good,"heldout":good},ex,ex),"SYNTHETIC_GATE_PASS")
        self.assertEqual(br.decision({"development":good,"heldout":good},ex,{"status":"unavailable"}),"INCONCLUSIVE_ENGINE_UNAVAILABLE")
    def test_runtime_original_preserved(self):
        import ocr_local
        from types import SimpleNamespace
        base={"text":"original","review":False,"reasons":[]}
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"x.png";Image.new("L",(200,100),255).save(p);u=SimpleNamespace(kind="image",image_path=p,figure_id="x")
            with patch("observer.observe",return_value=base.copy()),patch("recovery.recover",return_value={"status":"suggested","reason":"test","extra_calls":4,"suggested_text":"new\noriginal"}):
                result=ocr_local.audit_units([u],"eng",observer=True,recovery_shadow=True)[0]
            self.assertEqual(result["text"],"original");self.assertEqual(result["recovery_shadow"]["suggested_text"],"new\noriginal")
