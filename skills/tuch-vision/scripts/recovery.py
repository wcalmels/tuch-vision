"""Experimental, bounded line recovery. Never replaces the original OCR transcription."""
from __future__ import annotations
from pathlib import Path
from PIL import Image,ImageOps,ImageFilter
import numpy as np
import tempfile,subprocess
from strategy import coverage
from multipath import recognize_tsv
from observer import norm

CANDIDATE_ID="vision-line-recovery-v1"
MAX_EXTRA_CALLS=6
MIN_CONFIDENCE=75

def layout(path):
    with Image.open(path) as im:
        if im.width>1600 or im.height>1200:return None
        gray=im.convert("L")
    a=np.asarray(gray,dtype=np.float32);h,w=a.shape
    if h<30 or w<60:return None
    bg=float(np.percentile(a,90))
    if bg<170:return None
    mask=bg-a>=25
    active=mask.sum(axis=1)>=max(3,int(w*.007))
    spans=[];start=None
    for i,flag in enumerate(list(active)+[False]):
        if flag and start is None:start=i
        elif not flag and start is not None:
            if i-start>=3:spans.append((start,i))
            start=None
    merged=[]
    for s,e in spans:
        if merged and s-merged[-1][1]<=3:merged[-1]=(merged[-1][0],e)
        else:merged.append((s,e))
    bands=[]
    for s,e in merged:
        chunk=mask[s:e,:];cols=np.flatnonzero(chunk.any(axis=0))
        if len(cols)>=max(12,int(w*.025)) and e-s<=max(45,int(h*.18)) and chunk.mean()<.55:
            bands.append((int(cols[0]),s,int(cols[-1])+1,e))
    if not 1<=len(bands)<=3 or mask.mean()>.18:return None
    return gray,bands,int(bg)

def merge(original,lines):
    """Exactly one recovered line, original lines as ordered exact subsequence.
    Reject ambiguous embedding (e.g. duplicated lines) rather than guess.
    """
    old=[norm(x) for x in original.splitlines() if x.strip()]
    proposed=[norm(x) for x in lines]
    if not old or len(proposed)!=len(old)+1 or any(not x for x in proposed):return None
    candidates=[i for i in range(len(proposed)) if proposed[:i]+proposed[i+1:]==old]
    if len(candidates)!=1:return None
    # Keep baseline lines verbatim (including internal whitespace); add only the missing line.
    result=[x for x in original.splitlines() if x.strip()]
    i=candidates[0];result.insert(i,lines[i])
    return "\n".join(result)

def recover(path,language,baseline):
    result={"candidate":CANDIDATE_ID,"status":"not_applicable","reason":"no_single_missing_line",
            "extra_calls":0,"suggested_text":None,"trace":[],"production_authorized":False}
    if language!="eng":return result|{"reason":"language_not_validated"}
    original=baseline["text"]
    c=coverage(path,original)
    if c["status"]!="evaluated" or c["ink_bands"]!=c["ocr_lines"]+1 or c["ocr_lines"]<1:
        return result
    geo=layout(path)
    if geo is None or len(geo[1])!=c["ink_bands"]:return result|{"reason":"geometry_budget_or_mismatch"}
    gray,bands,bg=geo;new=[]
    with tempfile.TemporaryDirectory(prefix="tuch-recovery-") as tmp:
        for i,(l,t,r,b) in enumerate(bands):
            # Crop the ink envelope itself; fresh background padding prevents adjacent lines entering.
            crop=gray.crop((l,t,r,b));views=[]
            for route,scale in (("contrast_scale2",2),("contrast_sharp_scale3",3)):
                result["extra_calls"]+=1
                try:
                    im=ImageOps.autocontrast(crop)
                    if scale==3:im=im.filter(ImageFilter.UnsharpMask(radius=1,percent=150,threshold=2))
                    im=ImageOps.expand(im,border=8,fill=255)
                    im=im.resize((im.width*scale,im.height*scale),Image.Resampling.LANCZOS)
                    p=Path(tmp)/"band.png";im.save(p)
                    item=recognize_tsv(p,language)
                    text=item["text"]
                    result["trace"].append({"band":i+1,"route":route,"confidence":item["confidence"],
                                             "text":text})
                    if not text.strip() or len([x for x in text.splitlines() if x.strip()])!=1 or item["confidence"]<MIN_CONFIDENCE:
                        return result|{"status":"abstained","reason":"insufficient_band_confidence"}
                    views.append(text.strip())
                except (ValueError,RuntimeError,OSError,subprocess.SubprocessError):
                    result["trace"].append({"band":i+1,"route":route,"status":"failed"})
                    return result|{"status":"abstained","reason":"route_failure"}
            if norm(views[0])!=norm(views[1]):
                return result|{"status":"abstained","reason":"band_disagreement"}
            new.append(views[0])
    suggestion=merge(original,new)
    if suggestion is None:return result|{"status":"abstained","reason":"baseline_not_unique_subsequence"}
    return result|{"status":"suggested","reason":"two_route_consensus_and_preserved_baseline",
                   "suggested_text":suggestion}
