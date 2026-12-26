import unittest,tempfile,json,sys
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from semantic import parse_table,reconcile,run,shadow_image
from benchmark_semantic import table,baseline,dispatch,invoice,O,D,I
class SemanticTests(unittest.TestCase):
    def test_multiline(self):self.assertEqual(len(baseline()["items"]),2)
    def test_evidence(self):self.assertGreater(baseline()["evidence"]["item:SALT"],0)
    def test_aligned(self):self.assertEqual(parse_table(table("order","PO-1",O,aligned=True),"eng")["status"],"checks_passed")
    def test_spanish_decimal(self):self.assertEqual(parse_table(table("order","PO-S",[("SALT","1,5","t","2","3")],lang="spa"),"spa")["status"],"checks_passed")
    def test_bad_row(self):self.assertIn("line_arithmetic_mismatch",parse_table(table("order","PO-1",[("SALT","2","t","2","5")]),"eng")["issues"])
    def test_malformed(self):self.assertIn("malformed_row",parse_table(table("order","PO-1",O).replace("SALT | 28","SALT 28"),"eng")["issues"])
    def test_duplicate(self):self.assertIn("duplicate_sku",parse_table(table("order","PO-1",O+O[:1]),"eng")["issues"])
    def test_missing_end(self):self.assertIn("unclosed_or_missing_table",parse_table(table("order","PO-1",O).replace("End items",""),"eng")["issues"])
    def test_extra_metadata(self):self.assertIn("unrecognized_metadata",parse_table(table("order","PO-1",O)+"\nDiscount: 100","eng")["issues"])
    def test_partial(self):self.assertEqual(reconcile(baseline(),[dispatch(),invoice()],"open")["status"],"partial")
    def test_closed(self):self.assertEqual(reconcile(baseline(),[dispatch(),dispatch("D2"),invoice(),invoice("I2")],"closed")["status"],"balanced")
    def test_remaining(self):self.assertEqual(reconcile(baseline(),[dispatch()],"open")["ledger"]["SALT"]["remaining_dispatch"],"14")
    def test_closed_incomplete(self):self.assertIn("closure_incomplete",reconcile(baseline(),[dispatch()],"closed")["issues"])
    def test_over_dispatch(self):self.assertIn("over_dispatch",reconcile(baseline(),[dispatch(rows=[("SALT","29","t")])],"open")["issues"])
    def test_over_invoice(self):self.assertIn("over_invoice",reconcile(baseline(),[invoice(rows=[("SALT","29","t","3000","87000")])],"open")["issues"])
    def test_dispatch_before_invoice(self):self.assertIn("invoice_exceeds_dispatch",reconcile(baseline(),[invoice()],"open")["issues"])
    def test_bad_ref(self):self.assertIn("reference_or_party_mismatch",reconcile(baseline(),[dispatch(ref="PO-X")],"open")["issues"])
    def test_unit(self):self.assertIn("unit_mismatch",reconcile(baseline(),[dispatch(rows=[("SALT","3","kg")])],"open")["issues"])
    def test_price(self):self.assertIn("unit_price_mismatch",reconcile(baseline(),[invoice(rows=[("SALT","14","t","1","14")])],"open")["issues"])
    def test_currency(self):self.assertIn("currency_mismatch",reconcile(baseline(),[invoice(currency="USD")],"open")["issues"])
    def test_duplicate_identity(self):self.assertIn("duplicate_document_identity",reconcile(baseline(),[dispatch(),dispatch()],"open")["issues"])
    def test_spanish_shadow_block(self):self.assertEqual(shadow_image(Path("missing.png"),"spa")["status"],"blocked")
    def test_shadow_does_not_promote(self):
        from types import SimpleNamespace
        from docintel import parse
        from benchmark_docintel import EN
        clean="\n".join(EN);bad="\n".join(EN[:-1])
        with patch("semantic.image_limit"),patch("semantic.probe",return_value={"languages":["eng"]}),patch("semantic.recognize",return_value=bad),patch("semantic.subprocess.run",return_value=SimpleNamespace(stdout=clean.encode())):
            r=shadow_image(Path("x.png"),"eng",parse)
        self.assertEqual(r["status"],"suggestion");self.assertEqual(r["baseline"]["status"],"review");self.assertFalse(r["promotion_authorized"])
    def test_manifest_duplicate_group(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);(p/"o.txt").write_text(table("order","PO-1",O));(p/"d.txt").write_text(table("dispatch","D",D))
            row={"order":"o","children":["d"],"closure":"open"}
            m={"schema":"vision-semantic/1","documents":[{"id":n,"file":n+".txt","language":"eng"} for n in ("o","d")],"groups":[row,row]}
            (p/"m.json").write_text(json.dumps(m))
            with self.assertRaises(ValueError):run(p,"m.json")
    def test_duplicate_bytes(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            for n in ("a","b"):(p/(n+".txt")).write_text(table("order","PO-1",O))
            m={"schema":"vision-semantic/1","documents":[{"id":n,"file":n+".txt","language":"eng"} for n in ("a","b")],"groups":[]}
            (p/"m.json").write_text(json.dumps(m));r=run(p,"m.json")
            self.assertIn("duplicate_source_bytes",r["documents"]["a"]["issues"]);self.assertFalse(r["production_authorized"])
if __name__=="__main__":unittest.main()
