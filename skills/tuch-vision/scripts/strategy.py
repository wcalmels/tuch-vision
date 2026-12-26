"""Bounded candidate observer: detects possible text-line omissions, not transcription truth."""
from __future__ import annotations
from PIL import Image
import numpy as np

CANDIDATE_ID="vision-line-coverage-v1"
def coverage(path, text):
    """Only a heuristic for dark ink on light, mostly horizontal text images."""
    with Image.open(path) as im:
        gray=im.convert("L")
        gray.thumbnail((1600,1200))
        a=np.asarray(gray,dtype=np.float32)
    h,w=a.shape
    if h<30 or w<60:
        return {"status":"not_applicable","reason":"small_image"}
    bg=float(np.percentile(a,90))
    if bg<170:
        return {"status":"not_applicable","reason":"not_light_background"}
    # Fixed thresholds, not fitted to the evaluation corpus.
    mask=(bg-a)>=25
    row=mask.sum(axis=1)
    active=row>=max(3, int(w*0.007))
    spans=[]
    start=None
    for i,flag in enumerate(list(active)+[False]):
        if flag and start is None:start=i
        elif not flag and start is not None:
            if i-start>=3:spans.append((start,i))
            start=None
    merged=[]
    for s,e in spans:
        if merged and s-merged[-1][1]<=3:merged[-1]=(merged[-1][0],e)
        else:merged.append((s,e))
    # Filter narrow/sparse bands and graphics with broad dense ink.
    bands=[]
    for s,e in merged:
        chunk=mask[s:e,:]
        cols=np.flatnonzero(chunk.any(axis=0))
        if len(cols)>=max(12,int(w*.025)) and e-s<=max(45,int(h*.18)) and chunk.mean()<.55:
            bands.append((s,e))
    if not 1<=len(bands)<=12 or mask.mean()>.18:
        return {"status":"not_applicable","reason":"ambiguous_layout"}
    line_count=sum(bool(line.strip()) for line in text.splitlines())
    return {"status":"evaluated","candidate":CANDIDATE_ID,"ink_bands":len(bands),
            "ocr_lines":line_count,"suggest_review":len(bands)>line_count}
