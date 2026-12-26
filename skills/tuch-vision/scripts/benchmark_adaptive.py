"""Calibrate a fixed discrete policy, then evaluate on untouched deterministic holdout."""
from __future__ import annotations
import argparse
import json
import hashlib
import random
import time
from pathlib import Path
import tempfile
from PIL import Image, ImageDraw, ImageFont, ImageFilter
from adaptive import ACTIONS, GROUPS, features, run_action, adaptive_recognize
from ocr_local import error_rates, recognize, probe

# Fixed design before validation. Distinct texts and nuisance levels.
FAMILIES=("normal","skew","faint","tiny","soft","mixed")
CAL_TEXT=("Chapter", "Pressure", "Figure", "Sample", "Reference", "Output")
TEST_TEXT=("Manuscript", "Voltage", "Diagram", "Batch", "Measurement", "Review")

def fixtures(split,font,tmp):
    rng=random.Random(501 if split=="calibration" else 502)
    stems=CAL_TEXT if split=="calibration" else TEST_TEXT
    for fi,family in enumerate(FAMILIES):
        for j in range(4):
            h=split=="holdout"
            size=32; angle=0; blur=0; fg=0; bg=255
            if family=="skew": angle=([8,-12,16,-20] if h else [6,-10,14,-18])[j]
            if family=="faint": fg=([170,190,205,220] if h else [160,180,200,215])[j];bg=235
            if family=="tiny":size=([10,12,14,16] if h else [9,11,13,15])[j]
            if family=="soft":size=22;blur=([1.2,1.8,2.4,3] if h else [1,1.6,2.2,2.8])[j]
            if family=="mixed":size=([15,19,23,27] if h else [14,18,22,26])[j];angle=([-7,11,-15,19] if h else [-5,9,-13,17])[j];fg=150;bg=230;blur=.6
            expected=f"{stems[fi]} {rng.randint(100,999)}\nValue {rng.randint(10,99)}.{rng.randint(10,99)}"
            im=Image.new("L",(720,210),bg)
            ImageDraw.Draw(im).multiline_text((45,30),expected,font=ImageFont.truetype(str(font),size),fill=fg,spacing=12)
            if angle: im=im.rotate(angle,resample=Image.Resampling.BICUBIC,fillcolor=bg)
            if blur: im=im.filter(ImageFilter.GaussianBlur(blur))
            p=Path(tmp)/f"{split}-{family}-{j}.png";im.save(p)
            yield {"id":p.stem,"family":family,"path":p,"expected":expected,"features":features(im)}

def calibrate(font,tmp):
    rows=[]
    for f in fixtures("calibration",font,tmp):
        scores={}
        for a in ACTIONS:
            try: t=run_action(f["path"],"eng",a,f["features"]);score=error_rates(f["expected"],t)["cer"]
            except Exception: score=1.0
            scores[a]=score
        rows.append({"id":f["id"],"group":f["features"]["group"],"family":f["family"],"cer":scores})
    rules={}; details={}
    for g in GROUPS:
        rr=[r for r in rows if r["group"]==g]
        means={a:sum(r["cer"][a] for r in rr)/len(rr) for a in ACTIONS} if rr else {}
        winner=min(ACTIONS,key=lambda a:means[a]) if rr else "original"
        # Fixed promotion gate: at least 3 samples, absolute CER gain >= .02,
        # and no case worsened more than .10 relative to original.
        if g=="blank" or len(rr)<3 or means["original"]-means[winner]<.02 or any(r["cer"][winner]-r["cer"]["original"]>.10 for r in rr):
            winner="original"
        rules[g]=winner
        details[g]={"n":len(rr),"mean_cer":means,"selected":winner}
    return {"schema":1,"language":"eng","rules":rules,"calibration":details,
            "protocol":{"calibration_seed":501,"holdout_seed":502,"min_group":3,"min_cer_gain":.02,"max_case_regression":.10},
            "calibration_rows":rows}

def evaluate(font,tmp,policy):
    rows=[]
    for f in fixtures("holdout",font,tmp):
        t=time.perf_counter();base=recognize(f["path"],"eng");bt=time.perf_counter()-t
        t=time.perf_counter();adapt=adaptive_recognize(f["path"],"eng",policy);at=time.perf_counter()-t
        b=error_rates(f["expected"],base);a=error_rates(f["expected"],adapt["text"])
        rows.append({"id":f["id"],"family":f["family"],"expected":f["expected"],"original":base,
            "adaptive":adapt["text"],"group":adapt["group"],"action":adapt["action"],"fallback":adapt["fallback"],
            "baseline_cer":b["cer"],"adaptive_cer":a["cer"],"baseline_wer":b["wer"],"adaptive_wer":a["wer"],
            "baseline_s":bt,"adaptive_s":at})
    n=len(rows)
    return {"backend":probe()["version"],"font":Path(font).name,"holdout_n":n,
        "baseline_cer":sum(r["baseline_cer"] for r in rows)/n,
        "adaptive_cer":sum(r["adaptive_cer"] for r in rows)/n,
        "baseline_wer":sum(r["baseline_wer"] for r in rows)/n,
        "adaptive_wer":sum(r["adaptive_wer"] for r in rows)/n,
        "improved":sum(r["adaptive_cer"]<r["baseline_cer"] for r in rows),
        "worsened":sum(r["adaptive_cer"]>r["baseline_cer"] for r in rows),
        "unchanged":sum(r["adaptive_cer"]==r["baseline_cer"] for r in rows),
        "mean_baseline_s":sum(r["baseline_s"] for r in rows)/n,
        "mean_adaptive_s":sum(r["adaptive_s"] for r in rows)/n,"rows":rows}

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--font",required=True);p.add_argument("--policy",required=True)
    p.add_argument("--results",required=True);a=p.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        pol=calibrate(a.font,tmp)
        with Path(a.policy).open("x",encoding="utf8") as f:json.dump(pol,f,indent=2)
        # Freeze via serialized bytes before generating any holdout sample.
        frozen=Path(a.policy).read_bytes()
        res=evaluate(a.font,tmp,json.loads(frozen))
        res["policy_sha256"]=hashlib.sha256(frozen).hexdigest()
        with Path(a.results).open("x",encoding="utf8") as f:json.dump(res,f,indent=2)
        print(json.dumps({k:v for k,v in res.items() if k!="rows"},indent=2))
