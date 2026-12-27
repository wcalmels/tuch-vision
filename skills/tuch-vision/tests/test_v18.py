import copy,json,tempfile,unittest,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from tiae import run,verify,digest,typed,read_json,main
from benchmark_tiae import base,pack,rule,claim
from tiae_adapters import semantic_manifest
class TIAETests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name);self.m=base(self.root)
        self.p=pack(rule("net","mul_eq","po.qty","po.price","po.net"))
    def result(self):return run(self.root,self.m,self.p)
    def status(self):return self.result()["body"]["findings"][0]["status"]
    def test_pass(self):self.assertEqual(self.status(),"PASS")
    def test_fail(self):self.m["claims"][2]["value"]="84001";self.assertEqual(self.status(),"FAIL")
    def test_conflict(self):self.m["claims"].append(claim("c","po.qty","29"));self.assertEqual(self.status(),"ABSTAIN")
    def test_duplicate_agree(self):self.m["claims"].append(claim("c","po.qty","28.0"));self.assertEqual(self.status(),"PASS")
    def test_missing(self):self.m["claims"].pop(2);self.assertEqual(self.status(),"ABSTAIN")
    def test_unresolved(self):self.m["claims"][2].update(state="unresolved",value=None);self.assertEqual(self.status(),"ABSTAIN")
    def test_hash_mismatch(self):self.m["sources"][0]["sha256"]="0"*64;self.assertEqual(self.status(),"ABSTAIN")
    def test_change_source(self):(self.root/"po.txt").write_text("different");self.assertEqual(self.status(),"ABSTAIN")
    def test_missing_source(self):self.m["sources"][0]["file"]="missing.txt";self.assertEqual(self.status(),"ABSTAIN")
    def test_different_unit(self):self.m["claims"][1]["unit"]="CLP/kg";self.assertEqual(self.status(),"ABSTAIN")
    def test_currency(self):self.m["claims"][2]["unit"]="USD";self.assertEqual(self.status(),"ABSTAIN")
    def test_exact_decimal(self):self.assertEqual(typed("0001.1000","decimal","t"),"1.1")
    def test_no_float(self):
        with self.assertRaises(ValueError):typed(1.2,"decimal","t")
    def test_bad_number(self):
        with self.assertRaises(ValueError):typed("NaN","decimal","t")
    def test_rule_op_reject(self):
        self.p["rules"][0]["op"]="eval"
        with self.assertRaises(ValueError):self.result()
    def test_duplicate_id(self):
        self.m["claims"].append(copy.deepcopy(self.m["claims"][0]))
        with self.assertRaises(ValueError):self.result()
    def test_traversal(self):
        self.m["sources"][0]["file"]="../outside"
        with self.assertRaises(ValueError):self.result()
    def test_symlink(self):
        (self.root/"link").symlink_to(self.root/"po.txt");self.m["sources"][0]["file"]="link"
        with self.assertRaises(ValueError):self.result()
    def test_duplicate_json_key(self):
        (self.root/"bad.json").write_text('{"x":1,"x":2}')
        with self.assertRaises(ValueError):read_json(self.root,"bad.json")
    def test_graph(self):
        r=self.result()["body"];self.assertIn({"from":"source:po","to":"claim:qty","relation":"declared_provenance"},r["graph"]["edges"])
        self.assertIn({"from":"claim:qty","to":"rule:net","relation":"operand"},r["graph"]["edges"])
        self.assertFalse(r["production_authorized"])
    def test_receipt(self):
        r=self.result();self.assertEqual(r,self.result());self.assertTrue(verify(r,r["receipt_sha256"])["digest_valid"])
    def test_tamper(self):
        r=self.result();anchor=r["receipt_sha256"];r["body"]["findings"][0]["status"]="FAIL";self.assertFalse(verify(r)["digest_valid"])
        r["receipt_sha256"]=digest(r["body"]);self.assertFalse(verify(r,anchor)["matches_external_anchor"])
    def test_abstain_no_authenticity(self):self.assertFalse(verify(self.result())["authenticity_verified"])
    def test_cli(self):
        (self.root/"m.json").write_text(json.dumps(self.m));(self.root/"p.json").write_text(json.dumps(self.p))
        args=["run","--project",str(self.root),"--manifest","m.json","--rules","p.json","--out","r.json"]
        self.assertEqual(main(args),0);self.assertEqual(main(args),2)
        self.assertEqual(main(["verify","--project",str(self.root),"--report","r.json"]),0)
    def test_semantic_review_unresolved(self):
        p=self.root/"r.json";p.write_text(json.dumps({"schema":"vision-semantic-result/1","documents":{"o":{"source_sha256":self.m["sources"][0]["sha256"],"status":"review","issues":["bad"],"fields":{"id":"PO-1","currency":"CLP","net":"84000"},"items":{}}}}))
        m=semantic_manifest(self.root,"r.json",{"o":"po.txt"})
        self.assertTrue(all(c["state"]=="unresolved" for c in m["claims"]))
    def test_adapter_missing_hash(self):
        (self.root/"r.json").write_text(json.dumps({"schema":"vision-semantic-result/1","documents":{"o":{"status":"blocked"}}}))
        with self.assertRaises(ValueError):semantic_manifest(self.root,"r.json",{"o":"po.txt"})
if __name__=="__main__":unittest.main()
