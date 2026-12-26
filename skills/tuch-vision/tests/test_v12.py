import json,sys,tempfile,unittest,itertools
from pathlib import Path
from unittest.mock import patch
from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import insight,benchmark_insight as bi,evolve
from recovery import merge
from selector import RouteCache
ROOT=Path(__file__).resolve().parents[1]
REG=ROOT/"references/insight-registry.json"

class InsightTests(unittest.TestCase):
    def test_sparse_feasibility(self):
        self.assertTrue(insight.partial_possible("A\nB",{2:"B",0:"X"}))
        self.assertFalse(insight.partial_possible("A\nB",{0:"X",2:"Y"}))
        self.assertFalse(insight.partial_possible("A",{2:"bad"}))
    def test_exhaustive_no_valid_merge_pruned(self):
        for n in (1,2):
            for old in itertools.product(("A","B"),repeat=n):
                baseline="\n".join(old)
                for lines in itertools.product(("A","B","C"),repeat=n+1):
                    if merge(baseline,list(lines)) is not None:
                        for m in range(1,len(lines)+1):
                            for indices in itertools.combinations(range(len(lines)),m):
                                self.assertTrue(insight.partial_possible(baseline,{i:lines[i] for i in indices}))
    def test_invalid_budget(self):
        for b in (-1,7,True,2.5):
            with self.assertRaises(ValueError):insight.insight("unused","eng",{"text":"x"},max_calls=b)
    def test_language_skip(self):
        self.assertEqual(insight.insight("unused","spa",{"text":"hola"},max_calls=6)["extra_calls"],0)
    def test_zero_budget(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"x.png";Image.new("L",(200,100),255).save(p)
            with patch("insight.coverage",return_value={"status":"evaluated","ink_bands":2,"ocr_lines":1}),patch("insight.layout",return_value=(Image.new("L",(200,100),255),[(2,2,50,20),(2,30,60,50)],255)),patch("insight.recognize_tsv") as ocr:
                r=insight.insight(p,"eng",{"text":"original"},max_calls=0)
            self.assertEqual(r["reason"],"budget_exhausted");self.assertEqual(r["extra_calls"],0);ocr.assert_not_called();self.assertIsNone(r["suggested_text"])
    def test_no_partial_suggestion_at_budget(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"x.png";Image.new("L",(200,100),255).save(p)
            def item(s):return {"text":s,"confidence":90,"chars":len(s)}
            with patch("insight.coverage",return_value={"status":"evaluated","ink_bands":2,"ocr_lines":1}),patch("insight.layout",return_value=(Image.new("L",(200,100),255),[(2,2,50,20),(2,30,60,50)],255)),patch("insight.recognize_tsv",side_effect=[item("new"),item("original"),item("new")]):
                r=insight.insight(p,"eng",{"text":"original"},max_calls=3)
            self.assertEqual(r["reason"],"budget_exhausted");self.assertEqual(r["extra_calls"],3);self.assertIsNone(r["suggested_text"])
    def test_two_stage_success(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"x.png";Image.new("L",(200,100),255).save(p)
            def item(s,c):return {"text":s,"confidence":c,"chars":len(s)}
            with patch("insight.coverage",return_value={"status":"evaluated","ink_bands":2,"ocr_lines":1}),patch("insight.layout",return_value=(Image.new("L",(200,100),255),[(2,2,50,20),(2,30,60,50)],255)),patch("insight.recognize_tsv",side_effect=[item("new",95),item("original",80),item("original",85),item("new",90)]):
                r=insight.insight(p,"eng",{"text":"original"},max_calls=4)
            self.assertEqual(r["status"],"suggested");self.assertEqual(r["suggested_text"],"new\noriginal");self.assertEqual(r["verify_order"],[2,1]);self.assertEqual(r["extra_calls"],4)
    def test_scout_rejects_before_verify(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"x.png";Image.new("L",(200,100),255).save(p)
            def item(s):return {"text":s,"confidence":95,"chars":len(s)}
            with patch("insight.coverage",return_value={"status":"evaluated","ink_bands":2,"ocr_lines":1}),patch("insight.layout",return_value=(Image.new("L",(200,100),255),[(2,2,50,20),(2,30,60,50)],255)),patch("insight.recognize_tsv",side_effect=[item("wrong1"),item("wrong2")]):
                r=insight.insight(p,"eng",{"text":"original"})
            self.assertEqual(r["reason"],"impossible_sparse_insertion");self.assertEqual(r["extra_calls"],2);self.assertFalse(r["verify_order"])
    def test_registry_four_records(self):
        r=json.loads(REG.read_text());p=json.loads((ROOT/"references/selector-registry.json").read_text())
        self.assertEqual(r["records"][:3],p["records"]);self.assertEqual(len(r["records"]),4)
        self.assertEqual(evolve.verify_registry(r),r["records"][-1]["record_sha256"])
    def test_reference_to_failed_predecessor(self):
        r=json.loads(REG.read_text());e=r["records"][-1]["result"]["evidence"]
        self.assertEqual(e["negative_reference"]["record_sha256"],r["records"][2]["record_sha256"])
        self.assertEqual(r["records"][2]["result"]["decision"],"REJECTED_BY_GATE")
    def test_missing_negative_reference(self):
        r=json.loads(REG.read_text());p=json.loads((ROOT/"references/recovery-registry.json").read_text())
        with self.assertRaises(ValueError):evolve.append(p,r["records"][-1]["result"])
    def test_budget_artifact_tamper(self):
        r=json.loads(REG.read_text())["records"][-1]["result"]
        r["evidence"]["splits"]["heldout"][0]["limited"]["extra_calls"]=5
        with self.assertRaises(ValueError):bi.check_result(r)
    def test_stage_trace_tamper(self):
        r=json.loads(REG.read_text())["records"][-1]["result"]
        row=next(x for x in r["evidence"]["splits"]["development"] if x["v12"]["trace"])
        row["v12"]["trace"][0]["stage"]="verify"
        with self.assertRaises(ValueError):bi.check_result(r)
    def test_no_retuning(self):
        a={"suggestion_differences":0,"extra_call_reduction":.09};b={"suggestion_differences":0,"extra_call_reduction":.2};engine={"status":"executed"}
        self.assertEqual(bi.decision({"development":a,"heldout":b},engine,engine),"REJECTED_BY_GATE")
        self.assertEqual(bi.decision({"development":b,"heldout":b},engine,engine),"SYNTHETIC_GATE_PASS")
    def test_runtime_preserves_and_limits(self):
        import ocr_local
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"x.png";Image.new("L",(200,100),255).save(p);u=SimpleNamespace(kind="image",image_path=p,figure_id="x")
            seen=[]
            def fake(path,lang,details,cache,budget):seen.append((cache,budget));return {"status":"abstained","reason":"budget_exhausted","budget":budget,"extra_calls":budget,"suggested_text":None,"cache_hits":0,"route_evaluations":budget}
            with patch("observer.observe",side_effect=lambda *a:{"text":"original","review":False}),patch("insight.insight",side_effect=fake):
                x=ocr_local.audit_units([u,u],"eng",observer=True,insight_shadow=True,insight_budget=4)
            self.assertIs(seen[0][0],seen[1][0]);self.assertEqual(seen[0][1],4);self.assertEqual(x[0]["text"],"original")
