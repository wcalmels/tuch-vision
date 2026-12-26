"""New paired synthetic benchmark; fit contextual policy exclusively on earlier evidence."""
from __future__ import annotations
import argparse,hashlib,json,random,tempfile
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont,ImageFilter
from supervisor import supervise,compile_policy,choice,context,CANDIDATE_ID,PARENT,TRAINING,MODES
from selector import select,RouteCache
from insight import insight
from recovery import recover,merge,MIN_CONFIDENCE
from observer import observe,norm,policy_digest
from ocr_local import error_rates,probe
from engines import digest,flowcert,provenance,unavailable

SCHEMA="vision-supervisor-evidence/1"
SEEDS={"development":130417,"heldout":130441}
FAMILIES=("weak_top","weak_middle","weak_bottom","repeat_top","repeat_bottom","tiny","graphic","clean")
GATE={"min_cases_each_split":24,"max_suggestion_differences":0,"min_extra_call_reduction":.10,"max_extra_calls_per_image":6,"production_authorized":False}
def corpus(split,fonts,tmp):
    rng=random.Random(SEEDS[split])
    for fam in FAMILIES:
        for j in range(3):
            lines=[f"Ledger {rng.randint(100000,999999)}",f"Weight {rng.randint(10,999)} kg"]
            if fam=="weak_middle":lines.insert(1,f"Depot {rng.randint(10,99)}")
            if fam=="repeat_top":lines[0]="Cargo reference"
            if fam=="repeat_bottom":lines[1]="Checked receipt"
            im=Image.new("L",(860,280),246);d=ImageDraw.Draw(im)
            for i,line in enumerate(lines):
                fg=12;size=30
                if (fam=="weak_top" and i==0) or (fam=="weak_middle" and i==1) or (fam=="weak_bottom" and i==len(lines)-1):fg=[165,190,213][j];size=25
                if i==0 and fam in ("repeat_top","repeat_bottom"):fg=180;size=25
                if i==0 and fam=="tiny":fg=95;size=[10,12,14][j]
                d.text((31+i*4,31+i*69),line,fill=fg,font=ImageFont.truetype(fonts[i%2],size))
            if fam=="graphic":d.rectangle((34,190,300,202),fill=70)
            if j==2 and fam not in ("repeat_top","repeat_bottom"):im=im.filter(ImageFilter.GaussianBlur(.7))
            p=Path(tmp)/f"{split}-{fam}-{j}.png";im.save(p);yield p,fam,"\n".join(lines)
def tade_proposal():
    try:
        import discovery
        r={"id":CANDIDATE_ID,"dependencies":[PARENT],"domain":"Historical contextual cost supervisor",
           "tests":["prior_only_policy_fit","heldout_equivalence","cost_gate","budget","cache_replay"],
           "status":"CANDIDATE","production_authorized":False}
        if discovery.candidate_contract(r,{PARENT}) is not True:raise ValueError("candidate rejected")
        return {"status":"executed","scope":"metadata_gate","candidate":r,"module_sha256":provenance(discovery)}
    except Exception as exc:return unavailable(exc)
def compact(x):
    return {k:x[k] for k in ("status","suggested_text","extra_calls","production_authorized")}
def suggestion(x):return x["suggested_text"] if x["status"]=="suggested" else None

def check_child(row,s,cache,policy):
    child=s["child"];mode=s["choice"];ctx=context(row["baseline"],row["baseline_calls"])
    if s["production_authorized"] is not False or child["production_authorized"] is not False or s["policy_sha256"]!=digest(policy) or s["context"]!=ctx or s["budget"]!=6:raise ValueError("supervisor contract")
    if mode!="skip" and (mode,s["selection_reason"])!=choice(policy,ctx,6):raise ValueError("wrong policy choice")
    if any(s[k]!=child[k] for k in ("status","reason","extra_calls","suggested_text")) or not 0<=s["extra_calls"]<=6:raise ValueError("child mismatch")
    trace=child["trace"]
    if len(trace)>6:raise ValueError("route bound")
    if mode=="skip":
        if trace or s["extra_calls"] or suggestion(s) is not None or child["status"]!="not_applicable":raise ValueError("invalid skip")
        return
    if mode=="v10":
        if child["extra_calls"]!=len(trace):raise ValueError("attempt mismatch")
    else:
        if child["extra_calls"]!=sum(z["ocr_attempt"] for z in trace) or child["cache_hits"]!=sum(z["cache_hit"] for z in trace) or child["route_evaluations"]!=len(trace):raise ValueError("cache count")
        for z in trace:
            if z["cache_hit"] and z["ocr_attempt"]:raise ValueError("cache attempt overlap")
            if z.get("status")=="failed":
                if z["cache_hit"]:raise ValueError("failed cached")
                continue
            key=z["raster_sha256"]
            if not isinstance(key,str) or len(key)!=64:raise ValueError("raster key")
            old=cache.get(key);item={"text":z["text"],"confidence":z["confidence"],"chars":len("".join(z["text"].split()))}
            if z["cache_hit"]:
                if old is None or (old["text"],old["confidence"])!=(item["text"],item["confidence"]):raise ValueError("cache mismatch")
            elif old is not None or not z["ocr_attempt"]:raise ValueError("cache miss mismatch")
            else:cache.put(key,item)
    if suggestion(s) is not None:
        by={}
        for z in trace:
            k=(z["band"],z["route"])
            if k in by:raise ValueError("duplicate route")
            by[k]=z
        bands=sorted({k[0] for k in by});lines=[]
        if bands not in ([1,2],[1,2,3]) or len(by)!=2*len(bands):raise ValueError("route coverage")
        for i in bands:
            a,b=by[(i,"contrast_scale2")],by[(i,"contrast_sharp_scale3")]
            if not norm(a["text"]) or norm(a["text"])!=norm(b["text"]) or not all(MIN_CONFIDENCE<=z["confidence"]<=100 and len([l for l in z["text"].splitlines() if l.strip()])==1 for z in (a,b)):raise ValueError("consensus")
            lines.append(a["text"].strip())
        if merge(row["baseline"],lines)!=s["suggested_text"]:raise ValueError("unsafe suggestion")
    elif s["suggested_text"] is not None:raise ValueError("partial suggestion")

def summarize(rows,policy):
    if len(rows)<24 or len({r["id"] for r in rows})!=len(rows):raise ValueError("case count")
    out={"n":len(rows),"baseline_calls":0,"v10_extra":0,"v11_extra":0,"v12_extra":0,"supervisor_extra":0,
         "suggestion_differences":0,"v10_suggestions":0,"supervisor_suggestions":0,"v10_cer":0.0,"supervisor_cer":0.0,
         "v10_exact":0,"supervisor_exact":0,"choices":{k:0 for k in (*MODES,"skip")},"cache_hits":0}
    cache=RouteCache()
    for r in rows:
        sup=r["supervisor"];check_child(r,sup,cache,policy)
        out["choices"][sup["choice"]]+=1;out["cache_hits"]+=sup["cache_hits"];out["baseline_calls"]+=r["baseline_calls"]
        for k in MODES:
            x=r[k]
            if x["production_authorized"] is not False or not 0<=x["extra_calls"]<=6:raise ValueError("comparison budget")
            if suggestion(x) is not None and merge(r["baseline"],suggestion(x).splitlines())!=suggestion(x):raise ValueError("comparison merge")
            out[k+"_extra"]+=x["extra_calls"]
        out["supervisor_extra"]+=sup["extra_calls"];a=suggestion(r["v10"]);b=suggestion(sup)
        out["suggestion_differences"]+=a!=b;out["v10_suggestions"]+=a is not None;out["supervisor_suggestions"]+=b is not None
        for k,text in (("v10",a),("supervisor",b)):
            cer=error_rates(r["ground_truth"],text or r["baseline"])["cer"]
            if cer!=r[k+"_cer"]:raise ValueError("CER mismatch")
            out[k+"_cer"]+=cer;out[k+"_exact"]+=cer==0
    out["v10_cer"]/=len(rows);out["supervisor_cer"]/=len(rows)
    out["extra_call_reduction"]=1-out["supervisor_extra"]/out["v10_extra"] if out["v10_extra"] else 0.0
    return out
def decision(s,t,f):
    if t.get("status")!="executed" or f.get("status")!="executed":return "INCONCLUSIVE_ENGINE_UNAVAILABLE"
    return "SYNTHETIC_GATE_PASS" if all(x["suggestion_differences"]==0 and x["extra_call_reduction"]>=GATE["min_extra_call_reduction"] for x in s.values()) else "REJECTED_BY_GATE"

def evaluate(fonts,policy):
    if len(fonts)!=4 or not all(Path(f).is_file() for f in fonts):raise ValueError("four existing fonts required")
    t=tade_proposal();splits={}
    with tempfile.TemporaryDirectory() as tmp:
        for i,split in enumerate(SEEDS):
            rows=[];cache11=RouteCache();cache12=RouteCache();cache_sup=RouteCache()
            for p,family,truth in corpus(split,fonts[i*2:i*2+2],tmp):
                base=observe(p,"eng");v10=recover(p,"eng",base);v11=select(p,"eng",base,cache11);v12=insight(p,"eng",base,cache12,6)
                sup=supervise(p,"eng",base,policy,cache_sup,6)
                r={"id":p.stem,"family":family,"case_sha256":hashlib.sha256(p.read_bytes()).hexdigest(),"ground_truth":truth,
                   "baseline":base["text"],"baseline_calls":len(base["attempts"]),"v10":compact(v10),"v11":compact(v11),"v12":compact(v12),"supervisor":sup}
                for k in ("v10","supervisor"):r[k+"_cer"]=error_rates(truth,suggestion(r[k]) or base["text"])["cer"]
                rows.append(r)
            splits[split]=rows
    s={k:summarize(v,policy) for k,v in splits.items()}
    e={"schema":SCHEMA,"candidate":CANDIDATE_ID,"dependency":PARENT,"training_reference":policy["training_record_sha256"],"policy":policy,
       "gate":GATE,"seeds":SEEDS,"backend":probe()["version"],"observer_policy_sha256":policy_digest(),
       "candidate_source_sha256":hashlib.sha256(Path(__file__).with_name("supervisor.py").read_bytes()).hexdigest(),
       "font_sha256":[hashlib.sha256(Path(f).read_bytes()).hexdigest() for f in fonts],"tade":t,"splits":splits,"summaries":s,"production_authorized":False}
    f=flowcert(e);return {"evidence":e,"flowcert":f,"decision":decision(s,t,f),"production_authorized":False}
def check_result(r):
    e=r["evidence"]
    if e["schema"]!=SCHEMA or e["candidate"]!=CANDIDATE_ID or e["dependency"]!=PARENT or e["gate"]!=GATE or e["seeds"]!=SEEDS or e["production_authorized"] is not False or r["production_authorized"] is not False or e["policy"]["training_record_sha256"]!=e["training_reference"]:raise ValueError("contract")
    if set(e["splits"])!=set(SEEDS):raise ValueError("split mismatch")
    ids=[]
    for k,rows in e["splits"].items():
        for x in rows:
            if not x["id"].startswith(k+"-"):raise ValueError("split id")
            ids.append(x["case_sha256"])
    if len(set(ids))!=len(ids):raise ValueError("duplicate fixture")
    s={k:summarize(v,e["policy"]) for k,v in e["splits"].items()}
    if s!=e["summaries"]:raise ValueError("summary mismatch")
    f=r["flowcert"]
    if f["status"]=="executed" and f["digest"]!=digest(e):raise ValueError("digest mismatch")
    if decision(s,e["tade"],f)!=r["decision"]:raise ValueError("decision mismatch")
    return True
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--fonts",nargs=4,required=True);p.add_argument("--prior",type=Path,required=True);p.add_argument("--out",type=Path,required=True)
    a=p.parse_args();from evolve import append,verify_registry
    prior=json.loads(a.prior.read_text());verify_registry(prior)
    record=next((r for r in reversed(prior["records"]) if r["result"]["evidence"]["candidate"]==TRAINING),None)
    if record is None:raise ValueError("historical evidence absent")
    policy=compile_policy(record);result=evaluate(a.fonts,policy);reg=append(prior,result)
    with a.out.open("x",encoding="utf8") as f:json.dump(reg,f,ensure_ascii=False,separators=(",",":"))
    print(json.dumps({"decision":result["decision"],"policy":policy,"summary":result["evidence"]["summaries"],"head":verify_registry(reg)},indent=2))
if __name__=="__main__":main()
