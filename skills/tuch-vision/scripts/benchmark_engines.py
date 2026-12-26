"""Synthetic local integration check; requires separate trusted engines on PYTHONPATH."""
import json, tempfile, subprocess, sys, hashlib
from pathlib import Path
from tuch_vision.profile import init_manuscript
from engines import digest
from render_report import render
from PIL import Image, ImageDraw

def run():
    script=Path(__file__).with_name("audit.py")
    tests=[]
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)/"book";init_manuscript(root)
        def call(mode,out,extra=()):
            p=subprocess.run([sys.executable,str(script),mode,"--project",str(root),"--out",out,*extra],capture_output=True,text=True,timeout=60)
            assert p.returncode==0,p.stdout
            return json.loads(p.stdout)
        def set_chapters(n):
            entries=[{"id":f"approved{i}","status":"approved","words_current":100,"words_target":100} for i in range(n)]
            for e in entries: (root/"approved"/(e["id"]+".md")).write_text("Synthetic approved")
            entries += [{"id":"draft","status":"draft","words_current":20,"words_target":100,"needs_expansion":["a","b","c","d","e"]}]
            (root/"drafts/draft.md").write_text("Synthetic draft")
            (root/"state/manuscript_outline.json").write_text(json.dumps({"parts":[{"chapters":entries}]}))
        set_chapters(3)
        a=call("health","full.md",["--engines"]);r=a["engines"]["results"]
        assert all(x["status"]=="executed" for x in r.values()),r
        assert r["phics"]["review_count"]==1 and len(r["phics"]["rows"])==4,r["phics"]
        assert r["flowcert"]["digest"]==digest(a["engines"]["evidence"])
        assert r["tade"]["candidate"]["production_authorized"] is False
        tests.append({"case":"four chapters; three approved and one incomplete","pass":True,"results":r})
        b=call("health","repeat.md",["--engines"])
        assert b["engines"]["results"]==r, (b["engines"]["results"],r)
        tests.append({"case":"repeat: identical engine evidence and digest","pass":True})
        modified=dict(a["engines"]["evidence"],units=99)
        assert digest(modified)!=r["flowcert"]["digest"]
        tests.append({"case":"tampered unit count changes digest","pass":True})
        set_chapters(2)
        c=call("health","insufficient.md",["--engines"])
        assert c["engines"]["results"]["phics"]["reason"]=="minimum_three_approved_files" and c["status"]=="review"
        tests.append({"case":"two approved units: no invented PhiCS score","pass":True,"results":c["engines"]["results"]})
        d=call("health","default.md")
        assert d["engines"] is None and d["phics"]=="not_executed"
        tests.append({"case":"default mode does not invoke external engines","pass":True})
        im=Image.new("RGB",(700,180),"white"); ImageDraw.Draw(im).text((30,30),"Example 42",fill="black"); im.save(root/"screenshots"/"synthetic.png")
        e=call("screens","ocr.md",["--input","screenshots","--ocr","--observer","--engines"])
        assert e["engines"]["results"]["phics"]["reason"]=="no_editorial_baseline" and e["engines"]["results"]["flowcert"]["status"]=="executed"
        tests.append({"case":"OCR audit exports aggregate evidence; PhiCS not applied","pass":True,"results":e["engines"]["results"]})
    return {"version":"0.8.0","scope":"synthetic integration; real external modules; no accuracy calibration","tests":tests,"passed":len(tests)}
if __name__=="__main__":
    parser=__import__("argparse").ArgumentParser();parser.add_argument("json",type=Path);parser.add_argument("html",type=Path);args=parser.parse_args()
    result=run();args.json.write_text(json.dumps(result,indent=2,ensure_ascii=False)+"\n")
    report=["# TUCH-Vision V0.8 · Real engine integration","Synthetic fixtures. No production authorization or calibrated OCR improvement.","","| Test | Result |","|---|---|"]
    for t in result["tests"]: report.append(f"| {t['case']} | PASS |")
    from engines import markdown
    report += ["", "## Full synthetic editorial fixture", markdown({"results":result["tests"][0]["results"]})]
    args.html.write_text(render("\n".join(report)))
    print(json.dumps({"passed":result["passed"],"phics_reviews":result["tests"][0]["results"]["phics"]["review_count"]}))
