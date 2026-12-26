"""Local commercial pilot: authorized image + independently supplied transcription.
No network, no experimental routing, no automatic production authorization.
"""
from __future__ import annotations
import argparse,json,math,statistics,time,re,hashlib,sys
from pathlib import Path
from audit import inside,file_limit,image_limit,doctor
from ocr_local import recognize,error_rates

LANGS=("eng","spa")
KINDS=("synthetic_render","authorized_real")
MAX_CASES=60
MAX_TRUTH=4000
MAX_MANIFEST=65536
GATE={"min_real_cases_per_language":20,"max_mean_cer":.05,"max_case_cer":.20,
      "min_exact_rate":.80,"require_no_blocked_or_failed_cases":True,"production_authorized":False}
EXT={".png",".jpg",".jpeg",".webp",".bmp"}

def preflight(info=None):
    d=doctor() if info is None else info
    languages=d["native_ocr"]["languages"] if d["native_ocr"]["available"] else []
    result={lang:{"status":"available" if lang in languages and d["core_ready"] else "blocked",
                  "reason":None if lang in languages and d["core_ready"] else ("core_unavailable" if not d["core_ready"] else "language_model_unavailable")}
            for lang in LANGS}
    return {"schema":"vision-pilot-preflight/1","skill_version":d["skill_version"],"core_version":d["core_version"],"core_ready":d["core_ready"],
            "ocr_version":d["native_ocr"]["version"],"languages":result,
            "bilingual_environment_ready":all(x["status"]=="available" for x in result.values()),
            "experimental_engines_required":False,"production_authorized":False,
            "next_step":"Install missing trusted local language data separately; no automatic install."}

def validate_manifest(root,manifest_path):
    path=inside(root,manifest_path);file_limit(path)
    if path.stat().st_size>MAX_MANIFEST:raise ValueError("manifest too large")
    obj=json.loads(path.read_text(encoding="utf8"))
    if not isinstance(obj,dict) or set(obj)!={"schema","cases"} or obj["schema"]!="vision-pilot-manifest/1":raise ValueError("invalid manifest schema")
    cases=obj["cases"]
    if not isinstance(cases,list) or not 1<=len(cases)<=MAX_CASES:raise ValueError("case count 1..60 required")
    seen=set();images=set();prepared=[];total=0
    for x in cases:
        if not isinstance(x,dict) or set(x)!={"id","image","truth","language","source_kind"}:raise ValueError("invalid case fields")
        if not isinstance(x["id"],str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,80}",x["id"]) or x["id"] in seen:raise ValueError("duplicate or unsafe id")
        seen.add(x["id"])
        if x["language"] not in LANGS or x["source_kind"] not in KINDS:raise ValueError("unsupported language or source kind")
        im=inside(root,x["image"]);truth=inside(root,x["truth"])
        file_limit(im);file_limit(truth);image_limit(im)
        if im.suffix.lower() not in EXT or truth.suffix.lower()!=".txt":raise ValueError("unsupported image/truth type")
        if truth.stat().st_size>MAX_TRUTH*4:raise ValueError("ground truth byte limit")
        raw=truth.read_text(encoding="utf8")
        if not raw.strip() or len(raw)>MAX_TRUTH:raise ValueError("ground truth length")
        size=im.stat().st_size;total+=size
        if total>250*1024*1024:raise ValueError("image bytes budget")
        h=hashlib.sha256(im.read_bytes()).hexdigest()
        if h in images:raise ValueError("duplicate image bytes")
        images.add(h)
        prepared.append({"id":x["id"],"language":x["language"],"source_kind":x["source_kind"],"image":im,"truth":raw})
    return prepared

def summarize(rows):
    out={}
    for lang in LANGS:
        out[lang]={}
        for kind in KINDS:
            subset=[r for r in rows if r["language"]==lang and r["source_kind"]==kind]
            ok=[r for r in subset if r["status"]=="executed"]
            n=len(ok)
            out[lang][kind]={"submitted":len(subset),"executed":n,"blocked":sum(r["status"]=="blocked" for r in subset),
                             "failed":sum(r["status"]=="failed" for r in subset),"exact":sum(r["cer"]==0 for r in ok),
                             "mean_cer":statistics.mean(r["cer"] for r in ok) if n else None,
                             "mean_wer":statistics.mean(r["wer"] for r in ok) if n else None,
                             "max_cer":max(r["cer"] for r in ok) if n else None,
                             "mean_seconds":statistics.mean(r["seconds"] for r in ok) if n else None,
                             "p95_seconds":sorted(r["seconds"] for r in ok)[math.ceil(.95*n)-1] if n else None}
    return out

def decision(s,env):
    reasons=[]
    if not env["bilingual_environment_ready"]:reasons.append("bilingual_environment_not_ready")
    for lang in LANGS:
        r=s[lang]["authorized_real"]
        if r["executed"]<GATE["min_real_cases_per_language"]:reasons.append(lang+"_insufficient_real_examples")
        if r["blocked"] or r["failed"]:reasons.append(lang+"_real_execution_incomplete")
        if r["executed"] and (r["mean_cer"]>GATE["max_mean_cer"] or r["max_cer"]>GATE["max_case_cer"] or r["exact"]/r["executed"]<GATE["min_exact_rate"]):reasons.append(lang+"_quality_gate_failed")
    if any(r["blocked"] or r["failed"] for lang in s.values() for r in lang.values()):reasons.append("submitted_cases_incomplete")
    return {"status":"PILOT_EVIDENCE_GATE_PASS" if not reasons else "PILOT_BLOCKED","reasons":reasons,
            "production_authorized":False,"real_source_attestation":"operator_declared_not_independently_verified"}

def run(root,manifest,env=None):
    cases=validate_manifest(root,manifest);env=preflight() if env is None else env
    rows=[]
    for c in cases:
        row={k:c[k] for k in ("id","language","source_kind")}
        state=env["languages"][c["language"]]
        if state["status"]!="available":
            rows.append(row|{"status":"blocked","reason":state["reason"],"seconds":None,"cer":None,"wer":None});continue
        t=time.perf_counter()
        try:
            text=recognize(c["image"],c["language"])
            elapsed=time.perf_counter()-t
            # Bound quadratic edit-distance work; never truncate and silently score.
            if len(text)>MAX_TRUTH*2:raise ValueError("prediction exceeds metric budget")
            m=error_rates(c["truth"],text)
            rows.append(row|{"status":"executed","seconds":round(elapsed,6),"cer":m["cer"],"wer":m["wer"],"characters":m["characters"],"words":m["words"]})
        except (OSError,ValueError,RuntimeError,__import__("subprocess").SubprocessError) as exc:
            rows.append(row|{"status":"failed","reason":type(exc).__name__,"seconds":round(time.perf_counter()-t,6),"cer":None,"wer":None})
    s=summarize(rows)
    return {"schema":"vision-pilot-result/1","scope":"native_single_language_ocr_only","preflight":env,"gate":GATE,"summary":s,
            "decision":decision(s,env),"cases":rows,"timing_scope":"native OCR wall-clock only; excludes metric computation; environment-specific",
            "privacy":"metrics and operator case IDs only; no source images, paths, text or recognized content in output"}

def cli(argv=None):
    p=argparse.ArgumentParser(description=__doc__);subs=p.add_subparsers(dest="cmd",required=True);subs.add_parser("doctor")
    q=subs.add_parser("run");q.add_argument("--project",required=True);q.add_argument("--manifest",required=True);q.add_argument("--out",required=True)
    a=p.parse_args(argv)
    try:
        if a.cmd=="doctor":print(json.dumps(preflight(),ensure_ascii=False));return 0
        root=Path(a.project).resolve(strict=True)
        out=inside(root,a.out,exists=False)
        if not root.is_dir() or out.suffix.lower()!=".json" or out.exists() or not out.parent.is_dir():raise ValueError("new JSON output in authorized project required")
        r=run(root,a.manifest)
        with out.open("x",encoding="utf8") as f:json.dump(r,f,ensure_ascii=False,indent=2)
        print(json.dumps({"decision":r["decision"],"summary":r["summary"],"report":str(out)},ensure_ascii=False))
        return 0
    except Exception as exc:
        print(json.dumps({"status":"error","type":type(exc).__name__,"error":str(exc)}));return 2
if __name__=="__main__":raise SystemExit(cli())
