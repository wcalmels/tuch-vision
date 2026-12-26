import unittest,tempfile,json,sys
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from docintel import parse,match,run,main,extract
from benchmark_docintel import EN,ES,INV,DIS
class DocIntelTests(unittest.TestCase):
    def p(self,lines,lang="eng"):return parse("\n".join(lines),lang)
    def test_order(self):self.assertEqual(self.p(EN)["status"],"checks_passed")
    def test_spanish(self):self.assertEqual(self.p(ES,"spa")["fields"],self.p(EN)["fields"])
    def test_decimal(self):self.assertEqual(self.p(["Orden de compra",*ES[1:4],"Unidad: t","Precio unitario: 0,5","Moneda: CLP","Monto neto: 14"],"spa")["status"],"checks_passed")
    def test_invoice(self):self.assertEqual(self.p(INV)["status"],"checks_passed")
    def test_dispatch(self):self.assertEqual(self.p(DIS)["status"],"checks_passed")
    def test_bad_net(self):self.assertIn("net_arithmetic_mismatch",self.p(EN[:-1]+["Net amount: 0"])["issues"])
    def test_bad_total(self):self.assertIn("total_arithmetic_mismatch",self.p(INV[:-1]+["Total amount: 0"])["issues"])
    def test_grouping(self):self.assertIn("invalid:net",self.p(EN[:-1]+["Net amount: 84,000"])["issues"])
    def test_duplicate(self):self.assertNotIn("quantity",self.p(EN+["Quantity: 28"])["fields"])
    def test_missing(self):self.assertIn("missing:net",self.p(EN[:-1])["issues"])
    def test_unrecognized_line(self):self.assertIn("unrecognized_line",self.p(EN+["Discount: 2"])["issues"])
    def test_unexpected_field(self):self.assertIn("unexpected:tax",self.p(EN+["Tax amount: 1"])["issues"])
    def test_unrecognized(self):self.assertEqual(self.p(["unknown"])["status"],"review")
    def test_match(self):self.assertEqual(match(self.p(EN),self.p(INV))["status"],"checks_passed")
    def test_wrong_ref(self):self.assertIn("order_reference_mismatch",match(self.p(EN),self.p(DIS[:2]+["Order reference: PO-X"]+DIS[3:]))["issues"])
    def test_wrong_currency(self):self.assertIn("currency_mismatch",match(self.p(EN),self.p(INV[:7]+["Currency: USD"]+INV[8:]))["issues"])
    def test_qty_unit(self):self.assertIn("unit_mismatch",match(self.p(EN),self.p(DIS[:-1]+["Unit: kg"]))["issues"])
    def test_unresolved(self):self.assertEqual(match(self.p(EN[:-1]),self.p(INV))["issues"],["unresolved_document"])
    def test_invalid_date(self):self.assertIn("invalid:date",self.p(["Technical report","Date: 2026-02-30"])["issues"])
    def test_ocr_not_opted(self):
        with self.assertRaises(ValueError):extract(Path("x.png"),"eng",False)
    def test_ocr_model_blocked(self):
        with patch("docintel.image_limit"),patch("docintel.probe",return_value={"languages":["eng"]}),patch("docintel.recognize") as rec:
            with self.assertRaises(ValueError):extract(Path("x.png"),"spa",True)
            rec.assert_not_called()
    def test_report_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/"o.txt").write_text("\n".join(EN))
            m={"schema":"vision-docintel/1","documents":[{"id":"o","file":"o.txt","language":"eng"}],"links":[]}
            (root/"m.json").write_text(json.dumps(m))
            r=run(root,"m.json");self.assertFalse(r["production_authorized"]);self.assertTrue(r["documents"]["o"]["human_review_required"])
            args=["--project",d,"--manifest","m.json","--out","out.json"]
            self.assertEqual(main(args),0);self.assertEqual(main(args),2)
            m["documents"][0]["file"]="../no.txt";(root/"m.json").write_text(json.dumps(m))
            with self.assertRaises((ValueError,OSError)):run(root,"m.json")
    def test_multiple_full(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            for i,lines in [("o",EN),("a",INV),("b",INV)]:(root/(i+".txt")).write_text("\n".join(lines))
            m={"schema":"vision-docintel/1","documents":[{"id":i,"file":i+".txt","language":"eng"} for i in ("o","a","b")],"links":[{"order":"o","document":i,"relation":"full_order"} for i in ("a","b")]}
            (root/"m.json").write_text(json.dumps(m));r=run(root,"m.json")
            self.assertTrue(all("multiple_full_documents" in x["issues"] for x in r["links"]))
if __name__=="__main__":unittest.main()
