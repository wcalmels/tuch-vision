"""Bounded, opt-in confidence-guided OCR. Confidence is a heuristic, not accuracy."""
from __future__ import annotations
import csv, hashlib, io, json, math, re, shutil, subprocess, tempfile
from collections import OrderedDict
from pathlib import Path
from PIL import Image, ImageOps, ImageFilter
import numpy as np
from adaptive import features, GROUPS

POLICY = Path(__file__).resolve().parents[1]/"references/multipath-policy.json"
ROUTES={"original","deskew_contrast_scale2","deskew","contrast_sharp","contrast_sharp_scale2",
        "scale2","contrast_scale2","contrast","contrast_otsu"}
TIMEOUT=30
MAX_TSV=2_000_000

def load_policy():
    p=json.loads(POLICY.read_text())
    if p.get("schema")!=1 or p.get("max_calls")!=4 or set(p["group_routes"])!=set(GROUPS):
        raise ValueError("invalid multipath policy")
    for r in p["group_routes"].values():
        if len(r)!=3 or len(set(r))!=3 or not set(r)<=ROUTES-{"original"}:
            raise ValueError("invalid route list")
    return p

def policy_digest():
    return hashlib.sha256(POLICY.read_bytes()).hexdigest()

def parse_tsv(raw):
    lines=OrderedDict(); total=0; weighted=0.0
    for row in csv.DictReader(io.StringIO(raw),delimiter="\t",quoting=csv.QUOTE_NONE):
        if row.get("level")!="5":continue
        text=(row.get("text") or "").strip()
        if not text:continue
        try: conf=float(row.get("conf","-1"))
        except ValueError:continue
        if not math.isfinite(conf) or not 0<=conf<=100:continue
        key=tuple(row.get(i,"") for i in ("page_num","block_num","par_num","line_num"))
        lines.setdefault(key,[]).append(text)
        n=len(text);total+=n;weighted+=n*conf
    return {"text":"\n".join(" ".join(line) for line in lines.values()),
            "confidence":weighted/total if total else 0.0,"chars":total}

def recognize_tsv(path,language):
    exe=shutil.which("tesseract")
    if not exe or not re.fullmatch(r"[A-Za-z0-9_]+",language):raise ValueError("invalid OCR backend/language")
    r=subprocess.run([exe,str(path.resolve()),"stdout","-l",language,"--psm","6","tsv"],
        stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=TIMEOUT,check=False)
    if r.returncode or len(r.stdout)>MAX_TSV:raise RuntimeError("TSV recognition refused")
    return parse_tsv(r.stdout.decode("utf8",errors="replace"))

def otsu(im):
    hist=np.bincount(np.asarray(im,dtype=np.uint8).ravel(),minlength=256).astype(float)
    total=hist.sum(); cumulative=np.cumsum(hist); sums=np.cumsum(hist*np.arange(256))
    denom=cumulative*(total-cumulative)
    score=np.divide((sums[-1]*cumulative-sums*total)**2,denom,out=np.zeros(256),where=denom>0)
    threshold=int(np.argmax(score))
    return im.point(lambda n: 255 if n>threshold else 0)

def route_image(im,route,feat):
    if route not in ROUTES:raise ValueError("unknown route")
    if route=="original":return im.copy()
    if im.width*im.height>25_000_000:raise ValueError("image too large")
    im=ImageOps.grayscale(im)
    if "deskew" in route:
        im=im.rotate(feat["angle"],resample=Image.Resampling.BICUBIC,expand=True,fillcolor=255)
    if "contrast" in route:im=ImageOps.autocontrast(im,cutoff=.1)
    if "sharp" in route:im=im.filter(ImageFilter.UnsharpMask(radius=1.5,percent=170,threshold=2))
    if "otsu" in route:im=otsu(im)
    if "scale2" in route:
        if im.width*im.height*4>25_000_000 or max(im.size)*2>20000:raise ValueError("scale limit")
        im=im.resize((im.width*2,im.height*2),Image.Resampling.LANCZOS)
    if im.width*im.height>25_000_000 or max(im.size)>20000:raise ValueError("route limits")
    return im

def choose(original,candidates,p):
    """Require confidence margin and coverage; prefer original on ties."""
    eligible=[]
    for c in candidates:
        if not c["text"]:continue
        if not original["text"]:
            if c["chars"]>=p["minimum_recovery_chars"] and c["confidence"]>=p["minimum_recovery_confidence"]:
                eligible.append(c)
        elif (c["chars"]>=original["chars"]*p["minimum_length_ratio"]
              and c["confidence"]>=original["confidence"]+p["minimum_confidence_gain"]):
            eligible.append(c)
    return max(eligible,key=lambda c:c["confidence"]) if eligible else original

def multipath_recognize(path,language,p=None):
    p=p or load_policy()
    with Image.open(path) as src:
        feat=features(src)
        original=recognize_tsv(path,language)|{"action":"original"}
        attempts=[{k:original[k] for k in ("action","confidence","chars")}]
        candidates=[]
        if original["confidence"]<p["strong_confidence"] or not original["text"]:
            # English-only preprocessing policy; other installed languages still get native TSV.
            if language=="eng":
                with tempfile.TemporaryDirectory(prefix="tuch-mp-") as tmp:
                    for route in p["group_routes"][feat["group"]][:p["max_calls"]-1]:
                        try:
                            target=Path(tmp)/"route.png"
                            route_image(src,route,feat).save(target)
                            c=recognize_tsv(target,language)|{"action":route}
                            candidates.append(c)
                            attempts.append({k:c[k] for k in ("action","confidence","chars")})
                        except (ValueError,OSError,RuntimeError,subprocess.SubprocessError):
                            attempts.append({"action":route,"status":"failed"})
        winner=choose(original,candidates,p)
        return winner|{"group":feat["group"],"fallback":False,"attempts":attempts,
            "policy":"TV06-MP-01","selected_confidence":winner["confidence"]}
