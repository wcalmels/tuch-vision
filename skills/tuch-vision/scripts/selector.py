"""V0.11 conservative recovery selector: prefix feasibility + exact raster memoization."""
from __future__ import annotations
from collections import OrderedDict
from pathlib import Path
import hashlib, json, subprocess, tempfile
from PIL import Image,ImageOps,ImageFilter
from observer import norm
from strategy import coverage
from recovery import layout,merge,MIN_CONFIDENCE,MAX_EXTRA_CALLS
from multipath import recognize_tsv

CANDIDATE_ID="vision-recovery-selector-v1"
CACHE_LIMIT=128
CACHE_TEXT_LIMIT=4096

class RouteCache:
    """Ephemeral, bounded OCR results; never persisted, never stores raster bytes.
    Assumes a stable local Tesseract binary/configuration within a single run.
    """
    def __init__(self):
        self._entries=OrderedDict()
    def key(self,im,language,route):
        h=hashlib.sha256(json.dumps([im.mode,im.size,language,route],separators=(",",":")).encode())
        h.update(im.tobytes())
        return h.hexdigest()
    def get(self,key):
        if key not in self._entries:return None
        self._entries.move_to_end(key)
        return dict(self._entries[key])
    def put(self,key,item):
        if len(item["text"])>CACHE_TEXT_LIMIT:return
        self._entries[key]={"text":item["text"],"confidence":item["confidence"],"chars":item["chars"]}
        self._entries.move_to_end(key)
        while len(self._entries)>CACHE_LIMIT:self._entries.popitem(last=False)

def prefix_possible(original,lines):
    """A completion can only insert one line; reject impossible exact subsequences.
    Existing line order and text are invariant; wildcard represents unknown inserted line.
    """
    old=[norm(x) for x in original.splitlines() if x.strip()]
    seen=[norm(x) for x in lines]
    if not old or len(seen)>len(old)+1 or any(not x for x in seen):return False
    for i in range(len(old)+1):
        template=old[:i]+[None]+old[i:]
        if all(t is None or t==x for t,x in zip(template,seen)):return True
    return False

def select(path,language,baseline,cache=None):
    if cache is None:cache=RouteCache()
    result={"candidate":CANDIDATE_ID,"status":"not_applicable","reason":"no_single_missing_line",
            "extra_calls":0,"route_evaluations":0,"cache_hits":0,"suggested_text":None,"trace":[],
            "production_authorized":False}
    if language!="eng":return result|{"reason":"language_not_validated"}
    original=baseline["text"]
    c=coverage(path,original)
    if c["status"]!="evaluated" or c["ink_bands"]!=c["ocr_lines"]+1 or c["ocr_lines"]<1:return result
    geo=layout(path)
    if geo is None or len(geo[1])!=c["ink_bands"]:return result|{"reason":"geometry_budget_or_mismatch"}
    gray,bands,bg=geo;new=[]
    with tempfile.TemporaryDirectory(prefix="tuch-selector-") as tmp:
        for i,(l,t,r,b) in enumerate(bands):
            crop=gray.crop((l,t,r,b));views=[]
            for route,scale in (("contrast_scale2",2),("contrast_sharp_scale3",3)):
                result["route_evaluations"]+=1
                hit=False;key=None;attempted=False
                try:
                    im=ImageOps.autocontrast(crop)
                    if scale==3:im=im.filter(ImageFilter.UnsharpMask(radius=1,percent=150,threshold=2))
                    im=ImageOps.expand(im,border=8,fill=255)
                    im=im.resize((im.width*scale,im.height*scale),Image.Resampling.LANCZOS)
                    key=cache.key(im,language,route);item=cache.get(key)
                    if item is None:
                        result["extra_calls"]+=1;attempted=True
                        p=Path(tmp)/"band.png";im.save(p);item=recognize_tsv(p,language)
                        cache.put(key,item)
                    else:
                        hit=True;result["cache_hits"]+=1
                    text=item["text"]
                    result["trace"].append({"band":i+1,"route":route,"confidence":item["confidence"],
                                            "text":text,"cache_hit":hit,"ocr_attempt":attempted,"raster_sha256":key})
                    if not text.strip() or len([x for x in text.splitlines() if x.strip()])!=1 or item["confidence"]<MIN_CONFIDENCE:
                        return result|{"status":"abstained","reason":"insufficient_band_confidence"}
                    views.append(text.strip())
                    # Do not spend on corroboration when the first view makes any valid completion impossible.
                    if scale==2 and (not prefix_possible(original,new+views) or
                        (i==len(bands)-1 and merge(original,new+views) is None)):
                        return result|{"status":"abstained","reason":"impossible_unique_insertion"}
                except (ValueError,RuntimeError,OSError,subprocess.SubprocessError):
                    result["trace"].append({"band":i+1,"route":route,"status":"failed","cache_hit":False,"ocr_attempt":attempted,"raster_sha256":key})
                    return result|{"status":"abstained","reason":"route_failure"}
            if norm(views[0])!=norm(views[1]):return result|{"status":"abstained","reason":"band_disagreement"}
            new.append(views[0])
    suggestion=merge(original,new)
    if suggestion is None:return result|{"status":"abstained","reason":"baseline_not_unique_subsequence"}
    return result|{"status":"suggested","reason":"two_route_consensus_and_preserved_baseline","suggested_text":suggestion}
