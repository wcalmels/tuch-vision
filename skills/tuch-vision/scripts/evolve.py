"""Experimental strategy evaluation and append-only hash-linked result registry.
No arbitrary code generation, automatic activation, or scientific certification.
"""
from __future__ import annotations
import argparse, hashlib, json, tempfile, random, os, sys
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont,ImageFilter
from strategy import coverage,CANDIDATE_ID
from observer import observe,policy_digest
from ocr_local import error_rates,probe
from engines import digest,flowcert,provenance

ROOT=Path(__file__).resolve().parents[1]
GATE={"minimum_new_errors_each_split":2,"maximum_new_false_positives_each_split":0,
      "minimum_cases_each_split":24,"transcription_changed":False,"extra_ocr_calls":0}
SEEDS={"development":19091,"heldout":90193}
FAMILIES=("clean","faint_header","tiny_header","three_lines","one_line","skew")

def corpus(split,fonts,tmp):
    rng=random.Random(SEEDS[split])
    for family in FAMILIES:
        for j in range(4):
            path=Path(tmp)/f"{split}-{family}-{j}.png"
            val=rng.randint(10000,99999)
            header=f"Reference {val}"; body=f"Balance {rng.randint(100,999)}.{rng.randint(10,99)} USD"
            lines=[header,body]
            if family=="three_lines":lines+=["Reviewed sample"]
            if family=="one_line":lines=[body]
            bg=245; im=Image.new("L",(850,265),bg); draw=ImageDraw.Draw(im)
            for i,line in enumerate(lines):
                size=28+j*3; color=15
                if i==0 and family=="faint_header":color=[150,175,195,210][j]
                if i==0 and family=="tiny_header":size=[9,11,13,15][j];color=100
                f=ImageFont.truetype(fonts[(i+j)%len(fonts)],size)
                draw.text((45+i*3,35+i*62),line,font=f,fill=color)
            if family=="skew":im=im.rotate([-5,6,-10,12][j],resample=Image.Resampling.BICUBIC,fillcolor=bg)
            if j==3:im=im.filter(ImageFilter.GaussianBlur(.75))
            im.save(path)
            yield path, family, "\n".join(lines)

def summarize(rows):
    if len(rows)<GATE["minimum_cases_each_split"]:raise ValueError("insufficient split")
    if len({r["id"] for r in rows})!=len(rows):raise ValueError("duplicate cases")
    total={"n":len(rows),"errors":0,"baseline_flagged_errors":0,"challenger_flagged_errors":0,
           "baseline_false_positives":0,"challenger_false_positives":0,"new_errors":0,"new_false_positives":0,
           "applicable":0,"mean_cer":0.0,"total_ocr_calls":0}
    for r in rows:
        if not all(type(r[k]) is bool for k in ("error","baseline_review","challenger_review","applicable")):
            raise ValueError("invalid boolean evidence")
        if r["baseline_review"] and not r["challenger_review"]:raise ValueError("review cleared")
        err,base,chall=r["error"],r["baseline_review"],r["challenger_review"]
        total["errors"]+=err;total["baseline_flagged_errors"]+=err and base;total["challenger_flagged_errors"]+=err and chall
        total["baseline_false_positives"]+=(not err) and base;total["challenger_false_positives"]+=(not err) and chall
        total["new_errors"]+=err and chall and not base;total["new_false_positives"]+=(not err) and chall and not base
        total["applicable"]+=r["applicable"];total["mean_cer"]+=r["cer"];total["total_ocr_calls"]+=r["ocr_calls"]
    total["mean_cer"]/=len(rows)
    return total

def decision(summaries, tade, fc):
    if tade.get("status")!="executed" or fc.get("status")!="executed":
        return "INCONCLUSIVE_ENGINE_UNAVAILABLE"
    if all(s["new_errors"]>=GATE["minimum_new_errors_each_split"] and s["new_false_positives"]<=GATE["maximum_new_false_positives_each_split"] for s in summaries.values()):
        return "SYNTHETIC_GATE_PASS"
    return "REJECTED_BY_GATE"

def tade_proposal():
    from engines import unavailable
    try:
        import discovery
        record={"id":CANDIDATE_ID,"dependencies":[],"domain":"Experimental omitted-line review guard",
                "tests":["development_ground_truth","heldout_ground_truth","no_review_clearance","no_extra_ocr"],
                "status":"CANDIDATE","production_authorized":False}
        if discovery.candidate_contract(record,set()) is not True:raise ValueError("candidate rejected")
        return {"status":"executed","scope":"metadata_gate","candidate":record,"module_sha256":provenance(discovery)}
    except Exception as exc:return unavailable(exc)

def evaluate(fonts):
    if len(fonts)!=2 or not all(Path(f).is_file() for f in fonts):raise ValueError("two existing fixed font files required")
    t=tade_proposal(); splits={}
    with tempfile.TemporaryDirectory() as tmp:
        for split in SEEDS:
            rows=[]
            for p,family,truth in corpus(split,fonts,tmp):
                base=observe(p,"eng"); c=coverage(p,base["text"])
                err=error_rates(truth,base["text"])["cer"]
                rows.append({"id":p.stem,"family":family,"case_sha256":hashlib.sha256(p.read_bytes()).hexdigest(),
                             "ground_truth":truth,"transcription":base["text"],"cer":err,"error":err>0,
                             "baseline_review":base["review"],"challenger_review":base["review"] or c.get("suggest_review",False),
                             "applicable":c["status"]=="evaluated","coverage":c,"ocr_calls":len(base["attempts"])})
            splits[split]=rows
    summaries={k:summarize(v) for k,v in splits.items()}
    evidence={"schema":"vision-strategy-evidence/1","candidate":CANDIDATE_ID,"gate":GATE,"seeds":SEEDS,
              "backend":probe()["version"],"observer_policy_sha256":policy_digest(),
              "candidate_source_sha256":hashlib.sha256(Path(__file__).with_name("strategy.py").read_bytes()).hexdigest(),
              "font_sha256":[hashlib.sha256(Path(f).read_bytes()).hexdigest() for f in fonts],
              "tade":t,"splits":splits,"summaries":summaries,"production_authorized":False}
    # All data are generated synthetic fixtures; no user document text.
    f=flowcert(evidence)
    return {"evidence":evidence,"flowcert":f,"decision":decision(summaries,t,f),"production_authorized":False}

def check_result(result):
    e=result["evidence"]
    if e.get("schema")=="vision-supervisor-evidence/1":
        from benchmark_supervisor import check_result as check_supervisor
        return check_supervisor(result)
    if e.get("schema")=="vision-insight-evidence/1":
        from benchmark_insight import check_result as check_insight
        return check_insight(result)
    if e.get("schema")=="vision-selector-evidence/1":
        from benchmark_selector import check_result as check_selector
        return check_selector(result)
    if e.get("schema")=="vision-recovery-evidence/1":
        from benchmark_recovery import check_result as check_recovery
        return check_recovery(result)
    if e["candidate"]!=CANDIDATE_ID or e["gate"]!=GATE or e["seeds"]!=SEEDS or e["production_authorized"] is not False or result["production_authorized"] is not False:
        raise ValueError("invalid result contract")
    if set(e["splits"])!=set(SEEDS):raise ValueError("split mismatch")
    for split,rows in e["splits"].items():
        for row in rows:
            if not row["id"].startswith(split+"-"):raise ValueError("split id mismatch")
            cer=error_rates(row["ground_truth"],row["transcription"])["cer"]
            if cer!=row["cer"] or (cer>0)!=row["error"] or row["challenger_review"]!=(row["baseline_review"] or row["coverage"].get("suggest_review",False)):
                raise ValueError("inconsistent evidence")
    ids=[r["case_sha256"] for rows in e["splits"].values() for r in rows]
    if len(set(ids))!=len(ids):raise ValueError("duplicate fixture")
    summaries={k:summarize(v) for k,v in e["splits"].items()}
    if summaries!=e["summaries"]:raise ValueError("summary mismatch")
    f=result["flowcert"]
    if f["status"]=="executed" and f["digest"]!=digest(e):raise ValueError("evidence digest mismatch")
    if decision(summaries,e["tade"],f)!=result["decision"]:raise ValueError("decision mismatch")
    return True

def verify_registry(registry):
    if registry.get("schema")!="vision-strategy-registry/1":raise ValueError("schema mismatch")
    previous=None;seen=set();eligible=set();rejected={};earlier={}
    for record in registry["records"]:
        data={k:v for k,v in record.items() if k!="record_sha256"}
        if data["previous_sha256"]!=previous or digest(data)!=record["record_sha256"]:raise ValueError("chain mismatch")
        if digest(data["result"]) in seen:raise ValueError("duplicate result")
        check_result(data["result"])
        evidence=data["result"]["evidence"]
        if evidence.get("schema") in ("vision-recovery-evidence/1","vision-selector-evidence/1","vision-insight-evidence/1","vision-supervisor-evidence/1") and evidence["dependency"] not in eligible:raise ValueError("missing eligible predecessor")
        if evidence.get("schema")=="vision-insight-evidence/1":
            ref=evidence["negative_reference"]
            if rejected.get(ref["record_sha256"])!=ref["candidate"]:raise ValueError("missing rejected reference")
        if evidence.get("schema")=="vision-supervisor-evidence/1":
            from supervisor import compile_policy
            ref=evidence["training_reference"]
            if ref not in earlier or compile_policy(earlier[ref])!=evidence["policy"]:raise ValueError("policy not derived from earlier record")
        if data["result"]["decision"]=="REJECTED_BY_GATE":rejected[record["record_sha256"]]=evidence["candidate"]
        if data["result"]["decision"]=="SYNTHETIC_GATE_PASS":eligible.add(evidence["candidate"])
        seen.add(digest(data["result"]));previous=record["record_sha256"];earlier[previous]=record
    return previous

def append(registry,result):
    previous=verify_registry(registry);check_result(result)
    if any(digest(r["result"])==digest(result) for r in registry["records"]):raise ValueError("duplicate result")
    data={"previous_sha256":previous,"result":result}
    output={"schema":registry["schema"],"records":registry["records"]+[data|{"record_sha256":digest(data)}]}
    verify_registry(output)
    return output

def blank():return {"schema":"vision-strategy-registry/1","records":[]}

def cli():
    p=argparse.ArgumentParser(description=__doc__);s=p.add_subparsers(dest="cmd",required=True)
    a=s.add_parser("evaluate");a.add_argument("--fonts",nargs=2,required=True);a.add_argument("--prior",type=Path);a.add_argument("--out",type=Path,required=True)
    v=s.add_parser("verify");v.add_argument("registry",type=Path)
    args=p.parse_args()
    if args.cmd=="verify":
        r=json.loads(args.registry.read_text());print(json.dumps({"records":len(r["records"]),"head":verify_registry(r)}));return
    registry=json.loads(args.prior.read_text()) if args.prior else blank()
    verify_registry(registry)
    result=evaluate(args.fonts)
    registry=append(registry,result)
    with args.out.open("x",encoding="utf-8") as f:json.dump(registry,f,indent=2,ensure_ascii=False)
    print(json.dumps({"decision":result["decision"],"summary":result["evidence"]["summaries"],"head":verify_registry(registry)},indent=2))

if __name__=="__main__":cli()
