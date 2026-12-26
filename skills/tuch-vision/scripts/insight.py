"""Budgeted two-stage recovery candidate. No automatic replacement or promotion."""
from __future__ import annotations
from pathlib import Path
from PIL import Image,ImageOps,ImageFilter
import numpy as np
import tempfile,subprocess
from strategy import coverage
from recovery import layout,merge,MIN_CONFIDENCE,MAX_EXTRA_CALLS
from selector import RouteCache
from multipath import recognize_tsv
from observer import norm

CANDIDATE_ID="vision-budgeted-insight-v1"
ROUTES=("contrast_scale2","contrast_sharp_scale3")

def partial_possible(original,observations):
    """Check any single insertion template against sparse indexed scout observations."""
    old=[norm(x) for x in original.splitlines() if x.strip()]
    if not old or any(type(i) is not int or not 0<=i<=len(old) or not norm(x) for i,x in observations.items()):return False
    for i in range(len(old)+1):
        template=old[:i]+[None]+old[i:]
        if all(template[j] is None or template[j]==norm(x) for j,x in observations.items()):return True
    return False

def band_risk(crop):
    """Fixed geometric heuristic: prioritize lower contrast / shorter ink envelope."""
    a=np.asarray(crop,dtype=np.float32)
    contrast=float(np.percentile(a,90)-np.percentile(a,10))
    return (round(contrast,4),crop.height)

def insight(path,language,baseline,cache=None,max_calls=MAX_EXTRA_CALLS):
    if type(max_calls) is not int or not 0<=max_calls<=MAX_EXTRA_CALLS:raise ValueError("budget must be integer 0..6")
    if cache is None:cache=RouteCache()
    result={"candidate":CANDIDATE_ID,"status":"not_applicable","reason":"no_single_missing_line","budget":max_calls,
            "extra_calls":0,"route_evaluations":0,"cache_hits":0,"suggested_text":None,"trace":[],
            "scout_order":[],"verify_order":[],"production_authorized":False}
    if language!="eng":return result|{"reason":"language_not_validated"}
    original=baseline["text"];c=coverage(path,original)
    if c["status"]!="evaluated" or c["ink_bands"]!=c["ocr_lines"]+1 or c["ocr_lines"]<1:return result
    geo=layout(path)
    if geo is None or len(geo[1])!=c["ink_bands"]:return result|{"reason":"geometry_budget_or_mismatch"}
    gray,bands,_=geo
    crops=[gray.crop(b) for b in bands]
    order=sorted(range(len(crops)),key=lambda i:(band_risk(crops[i]),i))
    result["scout_order"]=[i+1 for i in order]
    first={};confidence={}
    with tempfile.TemporaryDirectory(prefix="tuch-insight-") as tmp:
        def route(i,stage):
            scale=2 if stage=="scout" else 3;name=ROUTES[scale-2]
            key=None;attempt=False;hit=False
            try:
                im=ImageOps.autocontrast(crops[i])
                if scale==3:im=im.filter(ImageFilter.UnsharpMask(radius=1,percent=150,threshold=2))
                im=ImageOps.expand(im,border=8,fill=255)
                im=im.resize((im.width*scale,im.height*scale),Image.Resampling.LANCZOS)
                key=cache.key(im,language,name);item=cache.get(key)
                if item is None:
                    if result["extra_calls"]>=max_calls:
                        return None,"budget_exhausted"
                    result["extra_calls"]+=1;attempt=True
                    p=Path(tmp)/"band.png";im.save(p);item=recognize_tsv(p,language);cache.put(key,item)
                else:
                    hit=True;result["cache_hits"]+=1
                result["route_evaluations"]+=1
                text=item["text"];conf=item["confidence"]
                result["trace"].append({"stage":stage,"band":i+1,"route":name,"confidence":conf,"text":text,
                                        "cache_hit":hit,"ocr_attempt":attempt,"raster_sha256":key})
                if not text.strip() or len([x for x in text.splitlines() if x.strip()])!=1 or conf<MIN_CONFIDENCE:
                    return None,"insufficient_band_confidence"
                return (text.strip(),conf),None
            except (ValueError,RuntimeError,OSError,subprocess.SubprocessError):
                result["route_evaluations"]+=1
                result["trace"].append({"stage":stage,"band":i+1,"route":name,"status":"failed","cache_hit":False,
                                        "ocr_attempt":attempt,"raster_sha256":key})
                return None,"route_failure"
        # Scout the hardest band first. Reject infeasible sparse line assignments before any corroboration.
        for i in order:
            item,reason=route(i,"scout")
            if reason:return result|{"status":"abstained","reason":reason}
            first[i],confidence[i]=item
            if not partial_possible(original,first):return result|{"status":"abstained","reason":"impossible_sparse_insertion"}
        suggestion=merge(original,[first[i] for i in range(len(crops))])
        if suggestion is None:return result|{"status":"abstained","reason":"impossible_unique_insertion"}
        # Spend corroboration budget only after a unique full insertion exists.
        verification=sorted(range(len(crops)),key=lambda i:(confidence[i],i))
        result["verify_order"]=[i+1 for i in verification]
        for i in verification:
            item,reason=route(i,"verify")
            if reason:return result|{"status":"abstained","reason":reason}
            if norm(item[0])!=norm(first[i]):return result|{"status":"abstained","reason":"band_disagreement"}
    return result|{"status":"suggested","reason":"two_route_consensus_and_preserved_baseline","suggested_text":suggestion}
