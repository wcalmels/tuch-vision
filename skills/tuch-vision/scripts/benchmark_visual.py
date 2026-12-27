"""Synthetic ruled grids and unchanged V0.15 OCR replay. No customer data."""
import tempfile,json,sys,time
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont,ImageFilter
from visual import detect_grid,grid_audit,checked_image,regional_shadow,run
from benchmark_docintel import fixtures,ORDER_EXPECT

def grid(rows=3,cols=3,variant="clean",labels=None):
    w,h=cols*156+20,rows*54+20;im=Image.new("L",(w,h),255);d=ImageDraw.Draw(im)
    for r in range(rows+1):d.line((10,10+r*54,w-10,10+r*54),fill=0,width=3)
    for c in range(cols+1):d.line((10+c*156,10,10+c*156,h-10),fill=0,width=3)
    if labels:
        font=ImageFont.truetype("/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf",24) if Path("/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf").exists() else ImageFont.truetype("DejaVuSans.ttf",24)
        for r,row in enumerate(labels):
            for c,value in enumerate(row):d.text((22+c*156,22+r*54),value,font=font,fill=0)
    if variant=="broken":d.rectangle((165,20,168,55),fill=255)
    if variant=="merged":d.rectangle((165,12,168,62),fill=255)
    if variant=="broken_horizontal":d.rectangle((20,63,120,66),fill=255)
    if variant=="rotated":im=im.rotate(5,fillcolor=255)
    if variant=="blur":im=im.filter(ImageFilter.GaussianBlur(.55))
    if variant=="blank":im=Image.new("L",(w,h),255)
    return im

def benchmark(engines=False):
    geometries=[];replay=[];labels=[["SKU","Quantity","Unit"],["SALT","28","t"],["SEAL","2","unit"]];ocr=None
    with tempfile.TemporaryDirectory() as d:
        root=Path(d)
        # Ground truth derived from renderer coordinates, not detector.
        for name,rows,cols,variant,expected in [
            ("clean",3,3,"clean","grid_detected"),("wide",2,5,"clean","grid_detected"),("single",1,2,"clean","grid_detected"),("tall",5,2,"clean","grid_detected"),
            ("blur",3,3,"blur","grid_detected"),("broken",3,3,"broken","abstain"),("merged",3,3,"merged","abstain"),("broken-h",4,4,"broken_horizontal","abstain"),("rotated",3,3,"rotated","abstain"),("blank",3,3,"blank","abstain"),("overbudget",7,7,"clean","abstain")]:
            im=grid(rows,cols,variant);g=detect_grid(im)
            ok=g["status"]==expected;err=None
            if expected=="grid_detected" and g["status"]==expected:
                err=max(abs(v-e) for v,e in zip(g["grid_x"]+g["grid_y"],[10+c*156 for c in range(cols+1)]+[10+r*54 for r in range(rows+1)])) if len(g["grid_x"])==cols+1 and len(g["grid_y"])==rows+1 else 999
                ok=ok and g["rows"]==rows and g["cols"]==cols and err<=2
            geometries.append({"id":name,"expected":expected,"actual":g["status"],"max_line_error_px":err,"outcome":"pass" if ok else "fail"})
        grid(labels=labels).save(root/"table.png")
        grid(variant="merged").save(root/"merged.png")
        (root/"manifest.json").write_text(json.dumps({"schema":"vision-visual/1","images":[{"id":"grid","file":"table.png","language":"eng","mode":"grid","roi":None},{"id":"merged","file":"merged.png","language":"eng","mode":"grid","roi":None}]}))
        r=run(root,"manifest.json",ocr=True,engines=engines)
        obs=r["images"]["grid"];cells=obs.get("cells",[])
        comparisons=[{"row":c["row"],"col":c["col"],"expected":labels[c["row"]][c["col"]],"actual":c["text"],"ocr_status":c["ocr_status"],"exact":c["text"]==labels[c["row"]][c["col"]]} for c in cells]
        ocr={"expected_cells":9,"observed_cells":len(cells),"exact":sum(x["exact"] for x in comparisons),"cells":comparisons,"calls":obs.get("ocr_calls"),"geometry_status":obs["status"]}
        old=root/"old";old.mkdir();fixtures(old)
        for id in ("ocr_en","ocr_degraded","ocr_es"):
            lang="spa" if id=="ocr_es" else "eng";p=old/(id+".png");im,roi=checked_image(p);t=time.perf_counter()
            s=regional_shadow(p,im,roi,lang)
            def quality(q):return None if q is None else {"status":q["status"],"matched_fields":sum(q["fields"].get(k)==v for k,v in ORDER_EXPECT.items()),"total_fields":len(ORDER_EXPECT),"issues":q["issues"]}
            replay.append({"id":id,"status":s["status"],"baseline":quality(s.get("baseline")),"routes":[quality(x) for x in s.get("routes",[])],"candidate":quality(s.get("candidate")),"calls":s.get("calls"),"seconds":round(time.perf_counter()-t,3)})
    return {"scope":"synthetic grid geometry, nine cell OCR checks and historical replay; no real documents","geometry":geometries,"geometry_counts":{k:sum(x["outcome"]==k for x in geometries) for k in ("pass","fail")},"grid_ocr":ocr,"regional_replay":replay,"engines":r.get("engines"),"production_authorized":False}
if __name__=="__main__":
    r=benchmark("--engines" in sys.argv);Path(sys.argv[1]).write_text(json.dumps(r,indent=2,ensure_ascii=False));print(json.dumps(r,indent=2))
