import json,sys,tempfile,unittest,itertools
from pathlib import Path
from unittest.mock import patch
from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import selector,benchmark_selector as bs,evolve
from recovery import merge
ROOT=Path(__file__).resolve().parents[1]
REG=ROOT/"references/selector-registry.json"

class SelectorTests(unittest.TestCase):
    def test_prefix_insertion(self):
        self.assertTrue(selector.prefix_possible("A\nB",["X","A"]))
        self.assertTrue(selector.prefix_possible("A\nB",["A","X"]))
        self.assertFalse(selector.prefix_possible("A\nB",["X","Y"]))
    def test_prefix_exhaustive_no_valid_merge_pruned(self):
        for n in (1,2):
            for old in itertools.product(("A","B"),repeat=n):
                baseline="\n".join(old)
                for lines in itertools.product(("A","B","C"),repeat=n+1):
                    if merge(baseline,list(lines)) is not None:
                        for i in range(1,len(lines)+1):self.assertTrue(selector.prefix_possible(baseline,list(lines[:i])))
    def test_cache_exact_raster(self):
        c=selector.RouteCache();a=Image.new("L",(10,10),255);b=a.copy()
        k=c.key(a,"eng","x");self.assertEqual(k,c.key(b,"eng","x"))
        b.putpixel((0,0),254);self.assertNotEqual(k,c.key(b,"eng","x"))
        self.assertNotEqual(k,c.key(a,"spa","x"));self.assertNotEqual(k,c.key(a,"eng","y"))
    def test_cache_lru(self):
        c=selector.RouteCache();x={"text":"a","confidence":99,"chars":1}
        for i in range(selector.CACHE_LIMIT):c.put(str(i),x)
        c.get("0");c.put("new",x)
        self.assertIsNone(c.get("1"));self.assertIsNotNone(c.get("0"));self.assertEqual(len(c._entries),selector.CACHE_LIMIT)
    def test_cache_text_size(self):
        c=selector.RouteCache();c.put("x",{"text":"a"*4097,"confidence":99,"chars":4097})
        self.assertIsNone(c.get("x"))
    def test_cache_isolation(self):
        a,b=selector.RouteCache(),selector.RouteCache();a.put("x",{"text":"a","confidence":99,"chars":1})
        self.assertIsNone(b.get("x"))
    def test_language_skip(self):
        self.assertEqual(selector.select("missing","spa",{"text":"hola"})["extra_calls"],0)
    def test_registry_preserves_parent(self):
        r=json.loads(REG.read_text());p=json.loads((ROOT/"references/recovery-registry.json").read_text())
        self.assertEqual(r["records"][:2],p["records"]);self.assertEqual(len(r["records"]),3)
        self.assertEqual(evolve.verify_registry(r),r["records"][-1]["record_sha256"])
    def test_rejection_retained(self):
        r=json.loads(REG.read_text())["records"][-1]["result"]
        self.assertEqual(r["decision"],"REJECTED_BY_GATE");self.assertFalse(r["production_authorized"])
    def test_cache_trace_tamper(self):
        r=json.loads(REG.read_text())["records"][-1]["result"]
        row=next(z for z in r["evidence"]["splits"]["heldout"] if z["v11"]["cache_hits"])
        trace=next(z for z in row["v11"]["trace"] if z["cache_hit"]);trace["text"]="fabricated"
        with self.assertRaises(ValueError):bs.check_result(r)
    def test_missing_parent(self):
        r=json.loads(REG.read_text())["records"][-1]["result"]
        with self.assertRaises(ValueError):evolve.append(evolve.blank(),r)
    def test_gate_no_retuning(self):
        ex={"status":"executed"};a={"suggestion_differences":0,"extra_call_reduction":.09375};b={"suggestion_differences":0,"extra_call_reduction":.2}
        self.assertEqual(bs.decision({"development":a,"heldout":b},ex,ex),"REJECTED_BY_GATE")
        self.assertEqual(bs.decision({"development":b,"heldout":b},ex,ex),"SYNTHETIC_GATE_PASS")
        self.assertEqual(bs.decision({"development":b,"heldout":b},ex,{"status":"unavailable"}),"INCONCLUSIVE_ENGINE_UNAVAILABLE")
    def test_no_cache_on_failure(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"x.png";Image.new("L",(200,100),255).save(p);c=selector.RouteCache()
            with patch("selector.coverage",return_value={"status":"evaluated","ink_bands":2,"ocr_lines":1}),patch("selector.layout",return_value=(Image.new("L",(200,100),255),[(2,2,50,20),(2,30,50,50)],255)),patch("selector.recognize_tsv",side_effect=RuntimeError):
                r=selector.select(p,"eng",{"text":"original"},c)
            self.assertEqual(r["status"],"abstained");self.assertEqual(len(c._entries),0);self.assertEqual(r["extra_calls"],1)
    def test_prefix_prune_avoids_second_route(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"x.png";Image.new("L",(200,100),255).save(p);c=selector.RouteCache()
            with patch("selector.coverage",return_value={"status":"evaluated","ink_bands":2,"ocr_lines":1}),patch("selector.layout",return_value=(Image.new("L",(200,100),255),[(2,2,50,20),(2,30,60,50)],255)),patch("selector.recognize_tsv",side_effect=[{"text":"insert","confidence":90,"chars":6},{"text":"insert","confidence":90,"chars":6},{"text":"wrong","confidence":90,"chars":5}]):
                r=selector.select(p,"eng",{"text":"original"},c)
            self.assertEqual(r["reason"],"impossible_unique_insertion");self.assertEqual(r["extra_calls"],3);self.assertIsNone(r["suggested_text"])
    def test_runtime_ephemeral_and_original(self):
        import ocr_local
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"x.png";Image.new("L",(200,100),255).save(p);u=SimpleNamespace(kind="image",image_path=p,figure_id="x")
            seen=[]
            def fake(path,lang,details,cache):seen.append(cache);return {"status":"suggested","reason":"test","extra_calls":4,"suggested_text":"new\noriginal","cache_hits":0,"route_evaluations":4}
            with patch("observer.observe",side_effect=lambda *a:{"text":"original","review":False}),patch("selector.select",side_effect=fake):
                x=ocr_local.audit_units([u,u],"eng",observer=True,selector_shadow=True);y=ocr_local.audit_units([u],"eng",observer=True,selector_shadow=True)
            self.assertIs(seen[0],seen[1]);self.assertIsNot(seen[0],seen[2]);self.assertEqual(x[0]["text"],"original");self.assertEqual(y[0]["recovery_shadow"]["suggested_text"],"new\noriginal")
