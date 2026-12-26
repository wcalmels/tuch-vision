"""Critical OCR observer: cross-route agreement and explicit human-review triggers."""
from __future__ import annotations
import json,hashlib,re,tempfile,subprocess
from pathlib import Path
from difflib import SequenceMatcher
from PIL import Image
from adaptive import features
from multipath import recognize_tsv, route_image, load_policy as load_mp, choose

POLICY=Path(__file__).resolve().parents[1]/"references/observer-policy.json"

def load_policy():
    p=json.loads(POLICY.read_text())
    if p.get("schema")!=1 or p.get("max_calls")!=4 or p.get("max_compare_chars")!=4096:
        raise ValueError("invalid observer policy")
    return p

def policy_digest():
    return hashlib.sha256(POLICY.read_bytes()).hexdigest()

def norm(text):return " ".join(text.split())

def similarity(a,b,cap=4096):
    a,b=norm(a),norm(b)
    if a==b:return 1.0 if a else 0.0
    if not a or not b:return 0.0
    # Bounded inexact comparison; full-string equality handled above.
    if max(len(a),len(b))>cap:return None
    return SequenceMatcher(None,a,b,autojunk=True).ratio()

def numbers(text):
    return tuple(re.findall(r"(?<![\w.])[+-]?\d+(?:[.,]\d+)*(?![\w.])",text))

def support(candidate,rows):
    val=norm(candidate["text"])
    return len({r["action"] for r in rows if val and norm(r["text"])==val})

def assess(rows,p,mp):
    original=rows[0]
    # Only candidates that satisfy the unchanged V0.6 confidence/coverage gate.
    eligible=[original]+[r for r in rows[1:] if choose(original,[r],mp) is r]
    best=choose(original,rows[1:],mp)
    # Prefer supported eligible transcription to an unsupported one; no token stitching.
    supported=[r for r in eligible if support(r,rows)>=p["minimum_exact_support"]]
    if supported:
        winner=max(supported,key=lambda r:(support(r,rows), r["confidence"],r["action"]=="original"))
    else:winner=best
    reasons=[]
    if not winner["text"]:reasons.append("empty")
    if winner["confidence"]<p["minimum_selected_confidence"]:reasons.append("low_confidence")
    count=support(winner,rows)
    if count<p["minimum_exact_support"]:reasons.append("insufficient_exact_agreement")
    credible=[r for r in rows if r["text"] and r["confidence"]>=p["credible_confidence"]]
    signatures={numbers(r["text"]) for r in credible}
    if len(signatures)>1:reasons.append("numeric_disagreement")
    for r in credible:
        s=similarity(winner["text"],r["text"],p["max_compare_chars"])
        if s is None:
            if "comparison_limit" not in reasons:reasons.append("comparison_limit")
        elif s<p["minimum_pair_similarity"]:
            if "text_disagreement" not in reasons:reasons.append("text_disagreement")
    return winner|{"review":bool(reasons),"reasons":reasons,"exact_support":count,
                   "credible_routes":len(credible),"observer_policy":p["policy_id"]}

def observe(path,language,p=None,mp=None):
    p=p or load_policy();mp=mp or load_mp()
    with Image.open(path) as im:
        feat=features(im)
        original=recognize_tsv(path,language)|{"action":"original"}
        rows=[original]
        trace=[{k:original[k] for k in ("action","confidence","chars")}]
        if language=="eng":
            with tempfile.TemporaryDirectory(prefix="tuch-observer-") as tmp:
                for route in mp["group_routes"][feat["group"]][:p["max_calls"]-1]:
                    # Stop after the second OCR call when exact agreement and high confidence.
                    if len(rows)>=2 and all(r["confidence"]>=p["early_agreement_confidence"] and norm(r["text"])==norm(original["text"]) for r in rows):
                        break
                    try:
                        target=Path(tmp)/"route.png";route_image(im,route,feat).save(target)
                        item=recognize_tsv(target,language)|{"action":route}
                        rows.append(item);trace.append({k:item[k] for k in ("action","confidence","chars")})
                    except (ValueError,RuntimeError,OSError,subprocess.SubprocessError):
                        trace.append({"action":route,"status":"failed"})
        result=assess(rows,p,mp)
        if len(rows)!=len(trace):
            result["reasons"].append("route_failure");result["review"]=True
        if language!="eng":
            result["reasons"].append("language_not_validated");result["review"]=True
        return result|{"group":feat["group"],"fallback":False,"attempts":trace}
