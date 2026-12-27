"""Bounded ruled-grid geometry and regional OCR hypotheses. Review-only."""
from __future__ import annotations
import argparse, hashlib, json, re, subprocess, tempfile
from pathlib import Path
import numpy as np
from PIL import Image, ImageOps
from audit import inside,file_limit,image_limit
from docintel import parse
from ocr_local import probe,recognize
MAX_CELLS=40
MAX_BANDS=16
MAX_CALLS=40
IMAGE_EXT={".png",".jpg",".jpeg",".webp",".bmp"}

def runs(mask):
    indices=np.flatnonzero(mask)
    if len(indices)==0:return []
    return [(int(g[0]),int(g[-1])+1) for g in np.split(indices,np.where(np.diff(indices)>1)[0]+1)]
def centers(mask):return [(a+b-1)//2 for a,b in runs(mask)]

def checked_image(p,roi=None):
    file_limit(p);image_limit(p)
    with Image.open(p) as raw:
        if getattr(raw,"n_frames",1)!=1:raise ValueError("single-frame image required")
        im=raw.convert("L")
    w,h=im.size
    if roi is None:roi=[0,0,w,h]
    if not isinstance(roi,list) or len(roi)!=4 or any(type(v)!=int for v in roi):raise ValueError("ROI must be four integer pixel coordinates")
    x0,y0,x1,y1=roi
    if not 0<=x0<x1<=w or not 0<=y0<y1<=h or min(x1-x0,y1-y0)<30:raise ValueError("invalid ROI")
    return im.crop(tuple(roi)),roi

def detect_grid(im):
    """Full-span dark horizontal/vertical rules in user-declared tight ROI."""
    a=np.asarray(im.convert("L"))<110;h,w=a.shape
    hr=runs(a.mean(axis=1)>=.78);vr=runs(a.mean(axis=0)>=.78)
    ys=[(a+b-1)//2 for a,b in hr];xs=[(a+b-1)//2 for a,b in vr]
    if len(xs)<2 or len(ys)<2 or (len(xs)-1)*(len(ys)-1)>MAX_CELLS:return {"status":"abstain","reason":"grid_count_or_budget"}
    if any(b-a<20 for a,b in zip(xs,xs[1:])) or any(b-a<20 for a,b in zip(ys,ys[1:])):return {"status":"abstain","reason":"narrow_cells"}
    # Require complete segment coverage to reject merged/broken cells and stray dividers.
    for (lo,hi) in hr:
        for x,y in zip(xs,xs[1:]):
            if a[lo:hi,x:y+1].any(axis=0).mean()<.95:return {"status":"abstain","reason":"broken_horizontal"}
    for (lo,hi) in vr:
        for y,z in zip(ys,ys[1:]):
            if a[y:z+1,lo:hi].any(axis=1).mean()<.95:return {"status":"abstain","reason":"broken_vertical"}
    # A missing full rule can look like a wider cell. Search each intact strip
    # for near-continuous thin internal separators not in the global lattice.
    # Any such evidence is ambiguous; do not merge cells.
    for y,z in zip(ys,ys[1:]):
        strip=a[y+3:z-2,:]
        if strip.shape[0]<12:continue
        for lo,hi in runs(strip.mean(axis=0)>=.95):
            mid=(lo+hi-1)//2
            if xs[0]+5<mid<xs[-1]-5 and hi-lo<=9 and min(abs(mid-x) for x in xs)>4:
                return {"status":"abstain","reason":"partial_vertical_separator"}
    for x,z in zip(xs,xs[1:]):
        strip=a[:,x+3:z-2]
        if strip.shape[1]<12:continue
        for lo,hi in runs(strip.mean(axis=1)>=.95):
            mid=(lo+hi-1)//2
            if ys[0]+5<mid<ys[-1]-5 and hi-lo<=9 and min(abs(mid-y) for y in ys)>4:
                return {"status":"abstain","reason":"partial_horizontal_separator"}
    # Reject thick rules, edge margins overly large or unexplained content outside grid.
    if any(b-a>9 for a,b in hr+vr) or xs[0]>.15*w or w-xs[-1]>.15*w or ys[0]>.15*h or h-ys[-1]>.15*h:return {"status":"abstain","reason":"ambiguous_frame"}
    boxes=[]
    for r in range(len(hr)-1):
        for c in range(len(vr)-1):
            box=[vr[c][1]+2,hr[r][1]+2,vr[c+1][0]-2,hr[r+1][0]-2]
            if min(box[2]-box[0],box[3]-box[1])<12:return {"status":"abstain","reason":"cell_interior_too_small"}
            boxes.append({"row":r,"col":c,"box":box})
    return {"status":"grid_detected","rows":len(hr)-1,"cols":len(vr)-1,"cells":boxes,"grid_x":xs,"grid_y":ys}

def ocr_crop(im,lang,psm=7):
    # Fixed invocation, white border mitigates tightly cropped single lines.
    with tempfile.TemporaryDirectory(prefix="tuch-visual-") as d:
        path=Path(d)/"crop.png";ImageOps.expand(im.convert("L"),border=12,fill=255).save(path)
        raw=subprocess.run(["tesseract",str(path),"stdout","-l",lang,"--psm",str(psm)],capture_output=True,timeout=15,check=True).stdout
        if len(raw)>4096:raise ValueError("crop OCR output budget")
        return raw.decode("utf8",errors="replace").strip()
def global_box(box,roi):return [box[0]+roi[0],box[1]+roi[1],box[2]+roi[0],box[3]+roi[1]]

def grid_audit(im,roi,lang,ocr=False):
    result=detect_grid(im)
    if result["status"]!="grid_detected":return result|{"human_review_required":True}
    rows=[];available=ocr and lang in probe()["languages"]
    for cell in result["cells"]:
        b=cell["box"];row=cell|{"box":global_box(b,roi),"text":None,"ocr_status":"not_requested" if not ocr else "language_unavailable"}
        if available:
            try:
                t=ocr_crop(im.crop(tuple(b)),lang);row.update({"text":t,"ocr_status":"read" if t else "empty_or_unread"})
            except (ValueError,OSError,subprocess.SubprocessError):row["ocr_status"]="failed"
        rows.append(row)
    result["grid_x"]=[x+roi[0] for x in result["grid_x"]];result["grid_y"]=[y+roi[1] for y in result["grid_y"]]
    result.update({"cells":rows,"human_review_required":True,"ocr_calls":len(rows) if available else 0,"production_authorized":False})
    return result

def bands(im):
    """Horizontal ink bands; refuse fragmented/over-budget layouts, never infer missing words."""
    a=np.asarray(im.convert("L"))<160;h,w=a.shape
    rr=runs(a.sum(axis=1)>=max(2,int(w*.002)))
    merged=[]
    for lo,hi in rr:
        if merged and lo-merged[-1][1]<=4:merged[-1][1]=hi
        else:merged.append([lo,hi])
    merged=[(lo,hi) for lo,hi in merged if hi-lo>=5]
    if not 2<=len(merged)<=MAX_BANDS:return []
    out=[]
    for lo,hi in merged:
        x=np.flatnonzero(a[lo:hi].any(axis=0))
        if not len(x) or hi-lo>h*.22:return []
        out.append([max(0,int(x[0])-4),max(0,lo-3),min(w,int(x[-1])+5),min(h,hi+3)])
    return out

def regional_shadow(path,im,roi,lang):
    if lang!="eng" or lang not in probe()["languages"]:return {"status":"blocked","reason":"english_model_required","human_review_required":True}
    # Full-image baseline only; CLI disallows ROI for shadow to guarantee like-for-like.
    baseline=parse(recognize(path,lang),lang);boxes=bands(im)
    if not boxes or 1+2*len(boxes)>MAX_CALLS:return {"status":"abstain","baseline":baseline,"reason":"band_budget_or_layout","human_review_required":True,"calls":1}
    lines=[[],[]];evidence=[]
    for b in boxes:
        crop=im.crop(tuple(b))
        try:
            first=ocr_crop(crop,lang,7)
            second=ocr_crop(ImageOps.autocontrast(crop).resize((crop.width*2,crop.height*2),Image.Resampling.BICUBIC),lang,7)
        except (ValueError,OSError,subprocess.SubprocessError):
            return {"status":"abstain","baseline":baseline,"reason":"crop_ocr_failed","human_review_required":True}
        lines[0].append(first);lines[1].append(second)
        evidence.append({"box":global_box(b,roi),"route_a":first,"route_b":second})
    r=[parse("\n".join(x),lang) for x in lines]
    candidate=None
    if baseline["status"]=="review" and all(x["status"]=="checks_passed" for x in r) and r[0]["type"]==r[1]["type"] and r[0]["fields"]==r[1]["fields"] and baseline["type"] in (None,r[0]["type"]) and all(r[0]["fields"].get(k)==v for k,v in baseline["fields"].items()):
        candidate=r[0]
    return {"status":"suggestion" if candidate else "abstain","baseline":baseline,"routes":r,"candidate":candidate,"regions":evidence,"calls":1+2*len(boxes),"human_review_required":True,"promotion_authorized":False}

def run(root,manifest,ocr=False,engines=False):
    p=inside(root,manifest);file_limit(p)
    if p.stat().st_size>65536:raise ValueError("manifest budget")
    m=json.loads(p.read_text(encoding="utf8"))
    if not isinstance(m,dict) or set(m)!={"schema","images"} or m["schema"]!="vision-visual/1" or not isinstance(m["images"],list) or not 1<=len(m["images"])<=8:raise ValueError("manifest")
    prepared=[];ids=set();paths=set();total=0
    for item in m["images"]:
        if not isinstance(item,dict) or set(item)!={"id","file","language","mode","roi"}:raise ValueError("schema")
        id=item["id"];mode=item["mode"];lang=item["language"];roi=item["roi"]
        if not isinstance(id,str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,48}",id) or id in ids or mode not in ("grid","regional_shadow") or lang not in ("eng","spa"):raise ValueError("image metadata")
        if mode=="regional_shadow" and (not ocr or roi is not None):raise ValueError("shadow requires explicit OCR and whole image")
        path=inside(root,item["file"]);file_limit(path)
        if path in paths or path.suffix.lower() not in IMAGE_EXT:raise ValueError("duplicate or non-image")
        total+=path.stat().st_size
        if total>100*1024*1024:raise ValueError("aggregate bytes")
        paths.add(path);ids.add(id);prepared.append((id,mode,lang,roi,path))
    data={}
    for id,mode,lang,roi,path in prepared:
        try:
            im,roi=checked_image(path,roi)
            r=grid_audit(im,roi,lang,ocr) if mode=="grid" else regional_shadow(path,im,roi,lang)
            r.update({"mode":mode,"source_sha256":hashlib.sha256(path.read_bytes()).hexdigest(),"roi":roi})
        except (ValueError,OSError,RuntimeError,subprocess.SubprocessError):
            r={"status":"blocked","reason":"image_or_ocr_unavailable","human_review_required":True}
        data[id]=r
    result={"schema":"vision-visual-result/1","images":data,"production_authorized":False}
    if engines:
        from engines import flowcert,tade
        stats={"images":len(data),"suggestions":sum(x["status"]=="suggestion" for x in data.values()),"reviews":sum(x["status"]!="grid_detected" for x in data.values())}
        digest=hashlib.sha256(json.dumps(result,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
        result["engines"]={"flowcert":flowcert(stats|{"report_sha256":digest}),"tade":tade(stats["reviews"]>0,"visual"),"phics":{"status":"not_applicable","reason":"no_validated_visual_baseline"}}
    return result

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--project",required=True);p.add_argument("--manifest",required=True);p.add_argument("--out",required=True)
    p.add_argument("--ocr",action="store_true");p.add_argument("--engines",action="store_true");a=p.parse_args(argv)
    try:
        root=Path(a.project).resolve(strict=True);out=inside(root,a.out,exists=False)
        if not root.is_dir() or out.suffix.lower()!=".json" or out.exists() or not out.parent.is_dir():raise ValueError("new JSON required")
        r=run(root,a.manifest,a.ocr,a.engines)
        with out.open("x",encoding="utf8") as f:json.dump(r,f,ensure_ascii=False,indent=2)
        print("Report written; review required");return 0
    except Exception as e:
        print(json.dumps({"status":"error","type":type(e).__name__}));return 2
if __name__=="__main__":raise SystemExit(main())
