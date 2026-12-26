import json,sys,tempfile,unittest,copy
from pathlib import Path
from unittest.mock import patch
from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import supervisor as sup,benchmark_supervisor as bs,evolve
from engines import digest
from selector import RouteCache
ROOT=Path(__file__).resolve().parents[1]
REG=ROOT/"references/supervisor-registry.json"
PRIOR=ROOT/"references/insight-registry.json"

class SupervisorTests(unittest.TestCase):
    def policy(self):return sup.compile_policy(json.loads(PRIOR.read_text())["records"][-1])
    def test_context(self):
        self.assertEqual(sup.context("line1\nline2",4),"2:4")
        self.assertEqual(sup.context("",2),"unknown")
        self.assertEqual(sup.context("line",9),"unknown")
    def test_prior_policy_context(self):
        p=self.policy();self.assertEqual(p["rules"]["1:2"]["selected"],"v12")
        self.assertEqual(p["rules"]["1:4"]["selected"],"v11")
        self.assertEqual(p["rules"]["2:2"]["selected"],"v10")
        self.assertEqual(p["rules"]["2:4"]["selected"],"v11")
    def test_fallback_unknown(self):
        self.assertEqual(sup.choice(self.policy(),"unknown",6),("v10","conservative_fallback"))
    def test_budget_overrides(self):
        self.assertEqual(sup.choice(self.policy(),"1:4",4),("v12","explicit_limited_budget"))
        for b in (-1,7,True):
            with self.assertRaises(ValueError):sup.choice(self.policy(),"1:2",b)
    def test_language_skip(self):
        p=self.policy();x=sup.supervise("missing","spa",{"text":"hola","attempts":[1,2]},p)
        self.assertEqual(x["choice"],"skip");self.assertEqual(x["extra_calls"],0)
    def test_context_dispatch(self):
        p=self.policy()
        with patch("supervisor.coverage",return_value={"status":"evaluated","ink_bands":2,"ocr_lines":1}),patch("supervisor.select",return_value={"status":"abstained","reason":"test","extra_calls":2,"suggested_text":None,"trace":[],"production_authorized":False}) as route:
            x=sup.supervise("unused","eng",{"text":"old","attempts":[1,2,3,4]},p)
        self.assertEqual(x["choice"],"v11");route.assert_called_once();self.assertIsNone(x["suggested_text"])
    def test_not_applicable_skip_no_route(self):
        with patch("supervisor.coverage",return_value={"status":"evaluated","ink_bands":1,"ocr_lines":1}),patch("supervisor.recover") as a,patch("supervisor.select") as b,patch("supervisor.insight") as c:
            x=sup.supervise("unused","eng",{"text":"old","attempts":[1,2]},self.policy())
        self.assertEqual(x["choice"],"skip");a.assert_not_called();b.assert_not_called();c.assert_not_called()
    def test_registry_five_records(self):
        r=json.loads(REG.read_text());p=json.loads(PRIOR.read_text())
        self.assertEqual(r["records"][:4],p["records"]);self.assertEqual(len(r["records"]),5)
        self.assertEqual(evolve.verify_registry(r),r["records"][-1]["record_sha256"])
    def test_policy_matches_prior(self):
        r=json.loads(REG.read_text())["records"][-1]["result"]["evidence"]
        self.assertEqual(r["policy"],self.policy())
    def test_policy_tamper(self):
        r=json.loads(REG.read_text())["records"][-1]["result"];r["evidence"]["policy"]["rules"]["1:2"]["selected"]="v10"
        with self.assertRaises(ValueError):bs.check_result(r)
    def test_missing_prior(self):
        r=json.loads(REG.read_text())["records"][-1]["result"]
        prior=json.loads((ROOT/"references/recovery-registry.json").read_text())
        with self.assertRaises(ValueError):evolve.append(prior,r)
    def test_trace_budget_tamper(self):
        r=json.loads(REG.read_text())["records"][-1]["result"]
        r["evidence"]["splits"]["heldout"][0]["supervisor"]["extra_calls"]=7
        with self.assertRaises(ValueError):bs.check_result(r)
    def test_gate_unchanged(self):
        a={"suggestion_differences":0,"extra_call_reduction":.09};b={"suggestion_differences":0,"extra_call_reduction":.2};e={"status":"executed"}
        self.assertEqual(bs.decision({"development":a,"heldout":b},e,e),"REJECTED_BY_GATE")
        self.assertEqual(bs.decision({"development":b,"heldout":b},e,e),"SYNTHETIC_GATE_PASS")
    def test_negative_history_not_promoted(self):
        p=self.policy();self.assertFalse(p["production_authorized"]);self.assertEqual(p["fallback"],"v10")
    def test_runtime_cache_and_preservation(self):
        import ocr_local
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"x.png";Image.new("L",(200,100),255).save(p);u=SimpleNamespace(kind="image",image_path=p,figure_id="x")
            seen=[]
            def fake(path,language,details,policy,cache,budget):
                seen.append((cache,budget));return {"status":"suggested","reason":"test","extra_calls":4,"suggested_text":"new\noriginal"}
            with patch("observer.observe",side_effect=lambda *a:{"text":"original","review":False}),patch("supervisor.load_policy",return_value=self.policy()),patch("supervisor.supervise",side_effect=fake):
                x=ocr_local.audit_units([u,u],"eng",observer=True,supervisor_shadow=True,supervisor_budget=4)
            self.assertIs(seen[0][0],seen[1][0]);self.assertEqual(seen[0][1],4);self.assertEqual(x[0]["text"],"original")
