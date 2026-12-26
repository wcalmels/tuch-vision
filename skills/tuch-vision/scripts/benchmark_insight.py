"""Fresh synthetic risk-budget evaluation with a four-call counterfactual."""
from __future__ import annotations
import argparse,hashlib,json,random,tempfile
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont,ImageFilter
from insight import insight,CANDIDATE_ID,ROUTES,partial_possible
from selector import select,RouteCache,CANDIDATE_ID as FAILED_PREDECESSOR
from recovery import recover,merge,CANDIDATE_ID as PARENT,MIN_CONFIDENCE
from observer import observe,norm,policy_digest
from ocr_local import probe,error_rates
from engines import digest,flowcert,provenance,unavailable
SCHEMA="vision-insight-evidence/1"
SEEDS={"development":120337,"heldout":120391}
FAMILIES=("faint_first","faint_middle","faint_last","repeat_header","repeat_footer","unique_tiny","graphic","clean")
GATE={"min_cases_each_split":24,"max_suggestion_differences":0,"min_extra_call_reduction":0.10,"max_extra_calls_per_image":6,"production_authorized":False}
LIMITED_BUDGET=4

def corpus(split,fonts,tmp):
    rng=random.Random(SEEDS[split])
    for fam in FAMILIES:
        for j in range(3):
            lines=[f"Series {rng.randint(10000,99999)}",f"Net {rng.randint(100,999)} kg"]
            if fam=="faint_middle":lines.insert(1,f"Region {rng.randint(10,99)}")
            if fam=="repeat_header":lines[0]="Dispatch reference"
            if fam=="repeat_footer":lines[1]="Archive verified"
            im=Image.new("L",(860,280),248);d=ImageDraw.Draw(im)
            for i,line in enumerate(lines):
                fg=15;size=30
                if (fam=="faint_first" and i==0) or (fam=="faint_middle" and i==1) or (fam=="faint_last" and i==len(lines)-1):
                    fg=[160,190,215][j];size=26
                if i==0 and fam in ("repeat_header","repeat_footer"):fg=178;size=25
                if i==0 and fam=="unique_tiny":fg=105;size=[10,12,15][j]
                d.text((32+i*5,30+i*68),line,fill=fg,font=ImageFont.truetype(fonts[i%2],size))
            if fam=="graphic":d.rectangle((35,190,270,202),fill=80)
            if j==2 and fam not in ("repeat_header","repeat_footer"):im=im.filter(ImageFilter.GaussianBlur(.65))
            p=Path(tmp)/f"{split}-{fam}-{j}.png";im.save(p);yield p,fam,"\n".join(lines)

def tade_proposal():
    try:
        import discovery
        r={"id":CANDIDATE_ID,"dependencies":[PARENT],"domain":"Risk-first scouting, staged corroboration, dynamic budget",
           "tests":["development_equivalence","heldout_equivalence","hard_budget","cache_replay"],
           "status":"CANDIDATE","production_authorized":False}
        if discovery.candidate_contract(r,{PARENT}) is not True:raise ValueError("candidate rejected")
        return {"status":"executed","scope":"metadata_gate","candidate":r,"module_sha256":provenance(discovery)}
    except Exception as exc:return unavailable(exc)

def suggestion(x):return x["suggested_text"] if x["status"]=="suggested" else None

def check_trace(row,x,cache,budget):
    if x["budget"]!=budget or x["production_authorized"] is not False or not 0<=x["extra_calls"]<=budget or x["route_evaluations"]!=len(x["trace"]) or x["route_evaluations"]>6:raise ValueError("budget contract")
    if x["cache_hits"]!=sum(z["cache_hit"] for z in x["trace"]) or x["extra_calls"]!=sum(z["ocr_attempt"] for z in x["trace"]):raise ValueError("attempt count")
    scout={};verified={};started_verify=False;scout_ids=[];verify_ids=[]
    for z in x["trace"]:
        i=z["band"];stage=z["stage"];key=z["raster_sha256"]
        if i not in (1,2,3) or stage not in ("scout","verify") or z["route"]!=ROUTES[stage=="verify"]:raise ValueError("stage route")
        if stage=="scout":
            if started_verify or i in scout_ids:raise ValueError("scout ordering")
            scout_ids.append(i)
        else:
            started_verify=True
            if i not in scout or i in verify_ids:raise ValueError("verify ordering")
            verify_ids.append(i)
        if z["cache_hit"] and z["ocr_attempt"]:raise ValueError("cache and attempt")
        if z.get("status")=="failed":
            if z["cache_hit"]:raise ValueError("failed cached")
            continue
        if not isinstance(key,str) or len(key)!=64:raise ValueError("raster digest")
        old=cache.get(key);item={"text":z["text"],"confidence":z["confidence"],"chars":len("".join(z["text"].split()))}
        if z["cache_hit"]:
            if old is None or (old["text"],old["confidence"])!=(item["text"],item["confidence"]):raise ValueError("cache mismatch")
        elif old is not None or not z["ocr_attempt"]:raise ValueError("invalid cache miss")
        else:cache.put(key,item)
        if stage=="scout":scout[i]=z
        else:verified[i]=z
    if scout_ids!=x["scout_order"][:len(scout_ids)] or verify_ids!=x["verify_order"][:len(verify_ids)]:raise ValueError("trace plan mismatch")
    if started_verify:
        if len(scout)!=len(x["scout_order"]) or merge(row["baseline"],[scout[i]["text"].strip() for i in sorted(scout)]) is None:raise ValueError("verification without feasible full scout")
    if x["status"]=="suggested":
        if set(scout)!=set(verified) or len(scout) not in (2,3) or sorted(scout)!=list(range(1,len(scout)+1)):raise ValueError("missing corroboration")
        lines=[]
        for i in sorted(scout):
            a,b=scout[i],verified[i]
            if not norm(a["text"]) or norm(a["text"])!=norm(b["text"]) or not all(MIN_CONFIDENCE<=z["confidence"]<=100 and len([ln for ln in z["text"].splitlines() if ln.strip()])==1 for z in (a,b)):raise ValueError("invalid consensus")
            lines.append(a["text"].strip())
        if merge(row["baseline"],lines)!=x["suggested_text"]:raise ValueError("invalid merge")
    elif x["suggested_text"] is not None:raise ValueError("abstention contains suggestion")

def summarize(rows):
    if len(rows)<24 or len({r["id"] for r in rows})!=len(rows):raise ValueError("case count")
    out={"n":len(rows),"baseline_calls":0,"v10_extra":0,"v11_extra":0,"v12_extra":0,"limited_extra":0,
         "v10_suggestions":0,"v11_suggestions":0,"v12_suggestions":0,"limited_suggestions":0,
         "suggestion_differences":0,"limited_differences":0,"budget_exhausted":0,"scout_pruned":0,"cache_hits":0,
         "v10_cer":0.0,"v12_cer":0.0,"limited_cer":0.0,"v10_exact":0,"v12_exact":0,"limited_exact":0}
    cache=RouteCache();limited=RouteCache()
    for r in rows:
        v10,v11,v12,l=[r[k] for k in ("v10","v11","v12","limited")]
        check_trace(r,v12,cache,6);check_trace(r,l,limited,LIMITED_BUDGET)
        if any(x["production_authorized"] is not False or not 0<=x["extra_calls"]<=6 for x in (v10,v11)):raise ValueError("baseline contract")
        for x in (v10,v11):
            if suggestion(x) is not None and merge(r["baseline"],suggestion(x).splitlines())!=suggestion(x):raise ValueError("baseline insertion")
        a,b,c,d=[suggestion(x) for x in (v10,v11,v12,l)]
        if d is not None and d!=c:raise ValueError("limited budget produced a different suggestion")
        out["baseline_calls"]+=r["baseline_calls"]
        for key,x in zip(("v10","v11","v12","limited"),(v10,v11,v12,l)):
            out[key+"_extra"]+=x["extra_calls"];out[key+"_suggestions"]+=suggestion(x) is not None
        out["suggestion_differences"]+=a!=c;out["limited_differences"]+=c!=d
        out["budget_exhausted"]+=l["reason"]=="budget_exhausted";out["scout_pruned"]+=v12["reason"] in ("impossible_sparse_insertion","impossible_unique_insertion")
        out["cache_hits"]+=v12["cache_hits"]
        for key,txt in (("v10",a),("v12",c),("limited",d)):
            cer=error_rates(r["ground_truth"],txt or r["baseline"])["cer"]
            if cer!=r[key+"_cer"]:raise ValueError("CER mismatch")
            out[key+"_cer"]+=cer;out[key+"_exact"]+=cer==0
    for k in ("v10_cer","v12_cer","limited_cer"):out[k]/=len(rows)
    out["extra_call_reduction"]=1-out["v12_extra"]/out["v10_extra"] if out["v10_extra"] else 0.0
    return out

def decision(s,t,f):
    if t.get("status")!="executed" or f.get("status")!="executed":return "INCONCLUSIVE_ENGINE_UNAVAILABLE"
    return "SYNTHETIC_GATE_PASS" if all(x["suggestion_differences"]==0 and x["extra_call_reduction"]>=GATE["min_extra_call_reduction"] for x in s.values()) else "REJECTED_BY_GATE"

def evaluate(fonts,negative_hash):
    if len(fonts)!=4 or not all(Path(f).is_file() for f in fonts):raise ValueError("four existing fonts required")
    t=tade_proposal();splits={}
    with tempfile.TemporaryDirectory() as tmp:
        for i,split in enumerate(SEEDS):
            rows=[];cache11=RouteCache();cache12=RouteCache();cache4=RouteCache()
            for p,family,truth in corpus(split,fonts[i*2:i*2+2],tmp):
                base=observe(p,"eng");v10=recover(p,"eng",base);v11=select(p,"eng",base,cache11)
                v12=insight(p,"eng",base,cache12,6);l=insight(p,"eng",base,cache4,LIMITED_BUDGET)
                r={"id":p.stem,"family":family,"case_sha256":hashlib.sha256(p.read_bytes()).hexdigest(),"ground_truth":truth,
                   "baseline":base["text"],"baseline_calls":len(base["attempts"]),"v10":v10,"v11":v11,"v12":v12,"limited":l}
                for k in ("v10","v12","limited"):r[k+"_cer"]=error_rates(truth,suggestion(r[k]) or base["text"])["cer"]
                rows.append(r)
            splits[split]=rows
    summaries={k:summarize(v) for k,v in splits.items()}
    e={"schema":SCHEMA,"candidate":CANDIDATE_ID,"dependency":PARENT,"negative_reference":{"candidate":FAILED_PREDECESSOR,"record_sha256":negative_hash},
       "gate":GATE,"seeds":SEEDS,"limited_budget":LIMITED_BUDGET,"backend":probe()["version"],"observer_policy_sha256":policy_digest(),
       "candidate_source_sha256":hashlib.sha256(Path(__file__).with_name("insight.py").read_bytes()).hexdigest(),
       "font_sha256":[hashlib.sha256(Path(f).read_bytes()).hexdigest() for f in fonts],"tade":t,"splits":splits,"summaries":summaries,"production_authorized":False}
    f=flowcert(e);return {"evidence":e,"flowcert":f,"decision":decision(summaries,t,f),"production_authorized":False}

def check_result(r):
    e=r["evidence"]
    if e["schema"]!=SCHEMA or e["candidate"]!=CANDIDATE_ID or e["dependency"]!=PARENT or e["negative_reference"]["candidate"]!=FAILED_PREDECESSOR or e["gate"]!=GATE or e["seeds"]!=SEEDS or e["limited_budget"]!=LIMITED_BUDGET or e["production_authorized"] is not False or r["production_authorized"] is not False:raise ValueError("invalid contract")
    if set(e["splits"])!=set(SEEDS):raise ValueError("split mismatch")
    ids=[]
    for split,rows in e["splits"].items():
        for row in rows:
            if not row["id"].startswith(split+"-"):raise ValueError("split id")
            ids.append(row["case_sha256"])
    if len(set(ids))!=len(ids):raise ValueError("duplicate fixture")
    s={k:summarize(v) for k,v in e["splits"].items()}
    if s!=e["summaries"]:raise ValueError("summary mismatch")
    f=r["flowcert"]
    if f["status"]=="executed" and f["digest"]!=digest(e):raise ValueError("digest mismatch")
    if decision(s,e["tade"],f)!=r["decision"]:raise ValueError("decision mismatch")
    return True

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--fonts",nargs=4,required=True);p.add_argument("--prior",type=Path,required=True);p.add_argument("--out",type=Path,required=True)
    a=p.parse_args();from evolve import append,verify_registry
    prior=json.loads(a.prior.read_text());verify_registry(prior)
    neg=next((x for x in prior["records"] if x["result"]["evidence"]["candidate"]==FAILED_PREDECESSOR and x["result"]["decision"]=="REJECTED_BY_GATE"),None)
    if neg is None:raise ValueError("negative result reference missing")
    result=evaluate(a.fonts,neg["record_sha256"]);reg=append(prior,result)
    with a.out.open("x",encoding="utf8") as f:json.dump(reg,f,indent=2,ensure_ascii=False)
    print(json.dumps({"decision":result["decision"],"summary":result["evidence"]["summaries"],"head":verify_registry(reg)},indent=2))
if __name__=="__main__":main()
