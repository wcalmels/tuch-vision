"""Fresh challenge set with numeric text; evaluate review flags and selection."""
from __future__ import annotations
import argparse,json,random,tempfile,time
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont,ImageFilter
from ocr_local import recognize,error_rates,probe
from multipath import multipath_recognize
from observer import observe,policy_digest

FAMILIES=("normal","skew","faint","tiny","blur","mixed","numeric")
def fixtures(fonts,tmp):
    rng=random.Random(704)
    for fam in FAMILIES:
        for j in range(6):
            size=30;angle=0;fg=0;bg=255;blur=0
            if fam=="skew":angle=[-5,10,-13,16,-19,22][j]
            if fam=="faint":fg=[130,155,175,195,210,220][j];bg=235
            if fam=="tiny":size=[9,11,12,14,16,18][j]
            if fam=="blur":size=22;blur=[.9,1.2,1.7,2.1,2.6,3.2][j]
            if fam=="mixed":size=[13,16,19,22,25,28][j];angle=[6,-8,12,-15,18,-20][j];fg=140;bg=235;blur=.9
            if fam=="numeric": size=[12,14,18,21,25,28][j];blur=[.1,.5,.9,1.2,1.4,1.7][j];angle=[0,0,5,-8,0,12][j]
            expected=f"Invoice {rng.randint(10000,99999)}\nNet {rng.randint(1,999)}.{rng.randint(10,99)} USD"
            if fam=="numeric":expected=f"Lot {rng.randint(100000,999999)}\nTotal {rng.randint(100,999)}.{rng.randint(10,99)} kg"
            im=Image.new("L",(840,240),bg);font=fonts[j%len(fonts)]
            ImageDraw.Draw(im).multiline_text((30+j*7,30),expected,font=ImageFont.truetype(font,size),fill=fg,spacing=16)
            if angle:im=im.rotate(angle,resample=Image.Resampling.BICUBIC,fillcolor=bg)
            if blur:im=im.filter(ImageFilter.GaussianBlur(blur))
            path=Path(tmp)/f"observer-{fam}-{j}.png";im.save(path)
            yield path,fam,expected,Path(font).name

def run(fonts):
    rows=[]
    with tempfile.TemporaryDirectory() as tmp:
        for path,fam,expected,font in fixtures(fonts,tmp):
            t=time.perf_counter();a=recognize(path,"eng");ta=time.perf_counter()-t
            t=time.perf_counter();b=multipath_recognize(path,"eng");tb=time.perf_counter()-t
            t=time.perf_counter();c=observe(path,"eng");tc=time.perf_counter()-t
            metrics={k:error_rates(expected,text) for k,text in (("base",a),("v06",b["text"]),("v07",c["text"]))}
            rows.append({"id":path.stem,"family":fam,"font":font,"expected":expected,
                "base":a,"v06":b["text"],"v07":c["text"],"metrics":metrics,"review":c["review"],
                "reasons":c["reasons"],"support":c["exact_support"],"action":c["action"],
                "attempts_v06":len(b["attempts"]),"attempts":c["attempts"],
                "seconds":{"base":ta,"v06":tb,"v07":tc}})
    n=len(rows);summary={}
    for mode in ("base","v06","v07"):
        summary[mode]={m:sum(r["metrics"][mode][m] for r in rows)/n for m in ("cer","wer")}
        summary[mode]["exact"]=sum(r["metrics"][mode]["cer"]==0 for r in rows)
        summary[mode]["mean_s"]=sum(r["seconds"][mode] for r in rows)/n
    matrix={"error_flagged":0,"error_unflagged":0,"correct_flagged":0,"correct_unflagged":0}
    for r in rows:
        key=("error" if r["metrics"]["v07"]["cer"]>0 else "correct")+("_flagged" if r["review"] else "_unflagged")
        matrix[key]+=1
    comp={}
    for k in ("base","v06"):
        diffs=[r["metrics"]["v07"]["cer"]-r["metrics"][k]["cer"] for r in rows]
        comp[k]={"improved":sum(x<0 for x in diffs),"equal":sum(x==0 for x in diffs),"worse":sum(x>0 for x in diffs)}
    return {"n":n,"seed":704,"backend":probe()["version"],"policy_sha256":policy_digest(),
        "summary":summary,"review_matrix":matrix,"comparison":comp,"mean_calls_v06":sum(r["attempts_v06"] for r in rows)/n,
        "mean_calls_v07":sum(len(r["attempts"]) for r in rows)/n,"max_calls_v07":max(len(r["attempts"]) for r in rows),
        "numeric_alerts":sum("numeric_disagreement" in r["reasons"] for r in rows),"rows":rows}

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--fonts",nargs="+",required=True);p.add_argument("--out",required=True);a=p.parse_args()
    d=run(a.fonts)
    with Path(a.out).open("x",encoding="utf8") as f:json.dump(d,f,indent=2)
    print(json.dumps({k:v for k,v in d.items() if k!="rows"},indent=2))
