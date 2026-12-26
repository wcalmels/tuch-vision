import sys, unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import engines

class EngineTests(unittest.TestCase):
    def test_digest_order(self):
        self.assertEqual(engines.digest({"a":1,"b":2}),engines.digest({"b":2,"a":1}))
    def test_missing_flowcert(self):
        with patch("engines.importlib.import_module",side_effect=ImportError):
            self.assertEqual(engines.flowcert({})["status"],"unavailable")
    def test_bad_digest(self):
        from types import SimpleNamespace
        with patch("engines.importlib.import_module",return_value=SimpleNamespace(sha256=lambda v:"wrong")):
            self.assertEqual(engines.flowcert({})["status"],"failed")
    def test_tade_no_review(self):
        self.assertEqual(engines.tade(False,"health")["status"],"not_applicable")
    def test_tade_rejection(self):
        from types import SimpleNamespace
        with patch("engines.importlib.import_module",return_value=SimpleNamespace(candidate_contract=lambda *a:False)):
            self.assertEqual(engines.tade(True,"health")["status"],"failed")
    def test_no_phics_baseline(self):
        self.assertEqual(engines.phics([])["reason"],"minimum_three_approved_files")
    def test_no_ocr_baseline(self):
        self.assertEqual(engines.phics(None)["status"],"not_applicable")
    def test_invalid_values(self):
        for v in (True, float("nan"), 1.01, -0.01, "1", None):
            with self.assertRaises(ValueError): engines.unit_float(v)
    def test_missing_engine_never_clear_review(self):
        with patch("engines.importlib.import_module",side_effect=ImportError):
            r=engines.bundle("health","review",1,"test",[])
        self.assertTrue(r["review"])
        self.assertEqual(r["results"]["flowcert"]["status"],"unavailable")
    def test_requested_health_unavailable_review(self):
        with patch("engines.flowcert",return_value={"status":"executed"}):
            self.assertTrue(engines.bundle("health","completed",1,"",[])["review"])
