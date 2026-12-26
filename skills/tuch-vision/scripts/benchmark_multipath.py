"""New deterministic synthetic challenge set; compare OCR, frozen V0.5 and V0.6."""
from __future__ import annotations
import argparse, json, random, time
from pathlib import Path
import tempfile
from PIL import Image,ImageDraw,ImageFont,ImageFilter
from ocr_local import recognize,error_rates,probe
from adaptive import adaptive_recognize,load_policy as load_v05
from multipath import multipath_recognize,load_policy,policy_digest

FAMILIES=("normal","skew","faint","tiny","blur","mixed")
TEXT=("Inventory","Technical sheet","Calibration","Section","Test result","Material")

def fixtures(fonts,tmp):
    rng=random.Random(603)
    for fi,fam in enumerate(FAMILIES):
        for j in range(6):
            size=30;angle=0;fg=0;bg=255;blur=0
            if fam=="skew":angle=[5,-9,13,-16,19,-22][j]
            if fam=="faint":fg=[125,150,175,195,210,220][j];bg=235
            if fam=="tiny":size=[9,10,12,14,15,17][j]
            if fam=="blur":size=22;blur=[.7,1.1,1.5,2.0,2.5,3.1][j]
            if fam=="mixed":size=[13,15,18,21,25,28][j];angle=[-6,8,-12,15,-18,20][j];fg=150;bg=235;blur=.8
            expected=f"{TEXT[fi]} {rng.randint(1000,9999)}\nReading {rng.randint(10,99)}.{rng.randint(10,99)} units"
            im=Image.new("L",(780,220),bg);font=fonts[j%len(fonts)]
            ImageDraw.Draw(im).multiline_text((40+j*4,25),expected,font=ImageFont.truetype(font,size),fill=fg,spacing=15)
            if angle:im=im.rotate(angle,resample=Image.Resampling.BICUBIC,fillcolor=bg)
            if blur:im=im.filter(ImageFilter.GaussianBlur(blur))
            p=Path(tmp)/f"challenge-{fam}-{j}.png";im.save(p)
            yield p,expected,fam,Path(font).name

def run(fonts):
    p05=load_v05(); p06=load_policy(); rows=[]
    with tempfile.TemporaryDirectory() as tmp:
        for path,expected,family,font in fixtures(fonts,tmp):
            t=time.perf_counter();base=recognize(path,"eng");tb=time.perf_counter()-t
            t=time.perf_counter();v05=adaptive_recognize(path,"eng",p05);t5=time.perf_counter()-t
            t=time.perf_counter();v06=multipath_recognize(path,"eng",p06);t6=time.perf_counter()-t
            metrics={k:error_rates(expected,text) for k,text in (("base",base),("v05",v05["text"]),("v06",v06["text"]))}
            rows.append({"id":path.stem,"family":family,"font":font,"expected":expected,
                "base":base,"v05":v05["text"],"v06":v06["text"],"metrics":metrics,
                "v05_action":v05["action"],"v06_action":v06["action"],"confidence":v06["confidence"],
                "attempts":v06["attempts"],"seconds":{"base":tb,"v05":t5,"v06":t6}})
    n=len(rows); summary={}
    for k in ("base","v05","v06"):
        summary[k]={m:sum(r["metrics"][k][m] for r in rows)/n for m in ("cer","wer")}
        summary[k]["mean_seconds"]=sum(r["seconds"][k] for r in rows)/n
        summary[k]["exact"]=sum(r["metrics"][k]["cer"]==0 for r in rows)
    comparisons={}
    for k in ("base","v05"):
        diffs=[r["metrics"]["v06"]["cer"]-r["metrics"][k]["cer"] for r in rows]
        comparisons[k]={"improved":sum(x<0 for x in diffs),"equal":sum(x==0 for x in diffs),"worse":sum(x>0 for x in diffs)}
    return {"seed":603,"backend":probe()["version"],"n":n,"policy_sha256":policy_digest(),
        "summary":summary,"vs":comparisons,"mean_attempts":sum(len(r["attempts"]) for r in rows)/n,
        "max_attempts":max(len(r["attempts"]) for r in rows),"rows":rows}

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--fonts",nargs="+",required=True);p.add_argument("--out",required=True);a=p.parse_args()
    d=run(a.fonts)
    with Path(a.out).open("x",encoding="utf8") as f:json.dump(d,f,indent=2)
    print(json.dumps({k:v for k,v in d.items() if k!="rows"},indent=2))
