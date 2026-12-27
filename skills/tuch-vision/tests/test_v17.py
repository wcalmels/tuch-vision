import unittest,tempfile,json,sys
from pathlib import Path
from unittest.mock import patch
from PIL import Image,ImageDraw
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from visual import detect_grid,grid_audit,checked_image,bands,regional_shadow,run,main
from benchmark_visual import grid
from benchmark_docintel import EN
class VisualTests(unittest.TestCase):
    def test_grid(self):
        r=detect_grid(grid());self.assertEqual((r["rows"],r["cols"]),(3,3))
    def test_coordinates(self):self.assertEqual(detect_grid(grid())["grid_x"],[10,166,322,478])
    def test_broken(self):self.assertEqual(detect_grid(grid(variant="broken"))["status"],"abstain")
    def test_merged(self):self.assertEqual(detect_grid(grid(variant="merged"))["status"],"abstain")
    def test_broken_horizontal(self):self.assertEqual(detect_grid(grid(4,4,"broken_horizontal"))["status"],"abstain")
    def test_blank(self):self.assertEqual(detect_grid(grid(variant="blank"))["status"],"abstain")
    def test_rotated(self):self.assertEqual(detect_grid(grid(variant="rotated"))["status"],"abstain")
    def test_budget(self):self.assertEqual(detect_grid(grid(7,7))["status"],"abstain")
    def test_no_ocr_by_default(self):
        with patch("visual.ocr_crop") as o:
            r=grid_audit(grid(),[0,0,488,182],"eng");o.assert_not_called();self.assertEqual(r["ocr_calls"],0)
    def test_missing_language(self):
        with patch("visual.probe",return_value={"languages":["eng"]}),patch("visual.ocr_crop") as o:
            r=grid_audit(grid(),[0,0,488,182],"spa",True);o.assert_not_called();self.assertEqual(r["cells"][0]["ocr_status"],"language_unavailable")
    def test_global_coords(self):
        a=grid_audit(grid(),[20,30,508,212],"eng");self.assertEqual(a["grid_x"][0],30);self.assertGreaterEqual(a["cells"][0]["box"][1],40)
    def test_roi(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"g.png";grid().save(p)
            with self.assertRaises(ValueError):checked_image(p,[-1,0,100,100])
    def test_roi_float(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"g.png";grid().save(p)
            with self.assertRaises(ValueError):checked_image(p,[0,0,100.0,100])
    def test_bands_blank(self):self.assertEqual(bands(Image.new("L",(400,200),255)),[])
    def test_bands(self):
        im=Image.new("L",(400,200),255);d=ImageDraw.Draw(im);d.rectangle((15,20,250,32),fill=0);d.rectangle((15,60,250,72),fill=0)
        self.assertEqual(len(bands(im)),2)
    def test_shadow_language(self):self.assertEqual(regional_shadow(Path("x"),Image.new("L",(100,100)),[0,0,100,100],"spa")["status"],"blocked")
    def test_shadow_preserves_baseline(self):
        im=Image.new("L",(100,100));boxes=[[0,i*10,90,i*10+8] for i in range(len(EN))]
        with patch("visual.probe",return_value={"languages":["eng"]}),patch("visual.recognize",return_value="\n".join(EN[:-1])),patch("visual.bands",return_value=boxes),patch("visual.ocr_crop",side_effect=[value for value in EN for _ in (0,1)]):
            r=regional_shadow(Path("x"),im,[0,0,100,100],"eng")
        self.assertEqual(r["status"],"suggestion");self.assertEqual(r["baseline"]["status"],"review");self.assertFalse(r["promotion_authorized"])
    def test_disagreement_abstains(self):
        im=Image.new("L",(100,100));boxes=[[0,i*10,90,i*10+8] for i in range(len(EN))]
        with patch("visual.probe",return_value={"languages":["eng"]}),patch("visual.recognize",return_value="\n".join(EN[:-1])),patch("visual.bands",return_value=boxes),patch("visual.ocr_crop",side_effect=[v for a,b in zip(EN,EN[:-1]+["Net amount: 1"]) for v in (a,b)]):
            r=regional_shadow(Path("x"),im,[0,0,100,100],"eng")
        self.assertEqual(r["status"],"abstain")
    def test_cli_no_overwrite(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);grid().save(p/"g.png");(p/"m.json").write_text(json.dumps({"schema":"vision-visual/1","images":[{"id":"g","file":"g.png","language":"eng","mode":"grid","roi":None}]}))
            a=["--project",d,"--manifest","m.json","--out","out.json"]
            self.assertEqual(main(a),0);self.assertEqual(main(a),2)
    def test_shadow_requires_opt_in(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);grid().save(p/"g.png");(p/"m.json").write_text(json.dumps({"schema":"vision-visual/1","images":[{"id":"g","file":"g.png","language":"eng","mode":"regional_shadow","roi":None}]}))
            with self.assertRaises(ValueError):run(p,"m.json")
if __name__=="__main__":unittest.main()
