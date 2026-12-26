"""Independent synthetic efficiency trial with repeated and unique raster bands."""
from __future__ import annotations
import argparse,hashlib,json,random,tempfile,time
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont,ImageFilter
from selector import select,RouteCache,CANDIDATE_ID,CACHE_LIMIT,prefix_possible
from recovery import recover,merge,CANDIDATE_ID as PARENT,MAX_EXTRA_CALLS,MIN_CONFIDENCE
from observer import observe,norm,policy_digest
from ocr_local import error_rates,probe
from engines import digest,flowcert,provenance,unavailable

SCHEMA="vision-selector-evidence/1"
SEEDS={"development":110231,"heldout":110269}
FAMILIES=("repeated_header","repeated_footer","unique_faint","tiny","middle","clean","skew","graphic")
GATE={"min_cases_each_split":24,"max_suggestion_differences":0,"min_extra_call_reduction":0.10,
      "max_extra_calls_per_image":6,"production_authorized":False}
def corpus(split,fonts,tmp):
    rng=random.Random(SEEDS[split])
    for family in FAMILIES:
        for j in range(3):
            lines=[f"Record {rng.randint(10000,99999)}",f"Mass {rng.randint(100,999)} kg"]
            if family=="repeated_header":lines[0]="Archive reference"
            if family=="repeated_footer":lines[1]="Verified copy"
            if family=="middle":lines.insert(1,f"Group {rng.randint(10,99)}")
            im=Image.new("L",(860,280),248);d=ImageDraw.Draw(im)
            for i,line in enumerate(lines):
                fg=15;size=30;f=fonts[i%2]
                if i==0 and family in ("repeated_header","repeated_footer","unique_faint","tiny"):
                    fg=175 if family!="tiny" else 100;size=11 if family=="tiny" else 27
                if family=="middle" and i==1:fg=195;size=25
                d.text((35+i*3,35+i*65),line,fill=fg,font=ImageFont.truetype(f,size))
            if family=="skew":im=im.rotate([-7,9,14][j],resample=Image.Resampling.BICUBIC,fillcolor=248)
            if family=="graphic":d.rectangle((35,190,310,202),fill=90)
            if j==2 and family not in ("repeated_header","repeated_footer"):im=im.filter(ImageFilter.GaussianBlur(.6))
            p=Path(tmp)/f"{split}-{family}-{j}.png";im.save(p);yield p,family,"\n".join(lines)

def tade_proposal():
    try:
        import discovery
        r={"id":CANDIDATE_ID,"dependencies":[PARENT],"domain":"Exact raster memoization and feasibility selector",
           "tests":["development_equivalence","heldout_equivalence","route_budget","cache_bounds"],
           "status":"CANDIDATE","production_authorized":False}
        if discovery.candidate_contract(r,{PARENT}) is not True:raise ValueError("candidate rejected")
        return {"status":"executed","scope":"metadata_gate","candidate":r,"module_sha256":provenance(discovery)}
    except Exception as exc:return unavailable(exc)

def suggestion(r):
    return r["suggested_text"] if r["status"]=="suggested" else None

def summarize(rows):
    if len(rows)<GATE["min_cases_each_split"] or len({r["id"] for r in rows})!=len(rows):raise ValueError("case count")
    out={"n":len(rows),"baseline_calls":0,"v10_extra_calls":0,"v11_extra_calls":0,"v11_cache_hits":0,
         "v11_branch_pruned":0,"suggestion_differences":0,"v10_suggestions":0,"v11_suggestions":0,
         "v10_mean_cer":0.0,"v11_mean_cer":0.0,"v10_exact":0,"v11_exact":0,"max_extra_v11":0}
    seen_cache=RouteCache()
    # Replay persisted cache evidence, including LRU evictions; no OCR replay claimed.
    for r in rows:
        b,v,w=r["baseline"],r["v10"],r["v11"]
        if v["production_authorized"] is not False or w["production_authorized"] is not False:raise ValueError("promotion")
        if not 0<=v["extra_calls"]<=6 or not 0<=w["extra_calls"]<=6 or w["route_evaluations"]!=len(w["trace"]) or not 0<=w["route_evaluations"]<=6:raise ValueError("budget")
        if w["cache_hits"]!=sum(z["cache_hit"] for z in w["trace"]) or w["extra_calls"]!=sum(z["ocr_attempt"] for z in w["trace"]) or any(z["ocr_attempt"] and z["cache_hit"] for z in w["trace"]):raise ValueError("cache count")
        if v["extra_calls"]!=len(v["trace"]):raise ValueError("baseline trace count")
        for z in w["trace"]:
            key=z["raster_sha256"]
            if z.get("status")=="failed":
                if z["cache_hit"]:raise ValueError("invalid failed cache hit")
                continue
            if not isinstance(key,str) or len(key)!=64:raise ValueError("raster key")
            old=seen_cache.get(key)
            item={"text":z["text"],"confidence":z["confidence"],"chars":len("".join(z["text"].split()))}
            # Cache chars are unused; compare contract fields that affect acceptance.
            if z["cache_hit"]:
                if old is None or old["text"]!=item["text"] or old["confidence"]!=item["confidence"]:raise ValueError("unsupported cache hit")
            else:
                if old is not None:raise ValueError("miss despite cache entry")
                seen_cache.put(key,item)
        for c in (v,w):
            if c["status"]=="suggested":
                if merge(b,c["suggested_text"].splitlines())!=c["suggested_text"]:raise ValueError("invalid insertion")
                trace=c["trace"];lines=[]
                for j in range(0,len(trace),2):
                    x,y=trace[j:j+2]
                    if x["route"]!="contrast_scale2" or y["route"]!="contrast_sharp_scale3" or x["band"]!=j//2+1 or y["band"]!=j//2+1 or norm(x["text"])!=norm(y["text"]) or min(x["confidence"],y["confidence"])<MIN_CONFIDENCE:raise ValueError("invalid consensus")
                    lines.append(x["text"].strip())
                if merge(b,lines)!=c["suggested_text"]:raise ValueError("trace mismatch")
            elif c["suggested_text"] is not None:raise ValueError("abstention suggestion")
        a=suggestion(v);z=suggestion(w);x=error_rates(r["ground_truth"],a or b)["cer"];y=error_rates(r["ground_truth"],z or b)["cer"]
        if (x,y)!=(r["v10_cer"],r["v11_cer"]):raise ValueError("CER mismatch")
        out["baseline_calls"]+=r["baseline_calls"];out["v10_extra_calls"]+=v["extra_calls"];out["v11_extra_calls"]+=w["extra_calls"]
        out["v11_cache_hits"]+=w["cache_hits"];out["v11_branch_pruned"]+=w["reason"]=="impossible_unique_insertion"
        out["suggestion_differences"]+=a!=z;out["v10_suggestions"]+=a is not None;out["v11_suggestions"]+=z is not None
        out["v10_mean_cer"]+=x;out["v11_mean_cer"]+=y;out["v10_exact"]+=x==0;out["v11_exact"]+=y==0
        out["max_extra_v11"]=max(out["max_extra_v11"],w["extra_calls"])
    out["v10_mean_cer"]/=len(rows);out["v11_mean_cer"]/=len(rows)
    out["extra_call_reduction"]=1-out["v11_extra_calls"]/out["v10_extra_calls"] if out["v10_extra_calls"] else 0.0
    return out

def decision(s,t,f):
    if t.get("status")!="executed" or f.get("status")!="executed":return "INCONCLUSIVE_ENGINE_UNAVAILABLE"
    return "SYNTHETIC_GATE_PASS" if all(x["suggestion_differences"]==0 and x["extra_call_reduction"]>=GATE["min_extra_call_reduction"] for x in s.values()) else "REJECTED_BY_GATE"

def evaluate(fonts):
    if len(fonts)!=4 or not all(Path(f).is_file() for f in fonts):raise ValueError("four existing font files required")
    t=tade_proposal();splits={}
    with tempfile.TemporaryDirectory() as tmp:
        for i,split in enumerate(SEEDS):
            rows=[];cache=RouteCache()
            for p,family,truth in corpus(split,fonts[i*2:i*2+2],tmp):
                base=observe(p,"eng")
                v=recover(p,"eng",base);w=select(p,"eng",base,cache)
                rows.append({"id":p.stem,"family":family,"case_sha256":hashlib.sha256(p.read_bytes()).hexdigest(),
                             "ground_truth":truth,"baseline":base["text"],"baseline_calls":len(base["attempts"]),
                             "v10":v,"v11":w,"v10_cer":error_rates(truth,suggestion(v) or base["text"])["cer"],
                             "v11_cer":error_rates(truth,suggestion(w) or base["text"])["cer"]})
            splits[split]=rows
    summaries={k:summarize(v) for k,v in splits.items()}
    e={"schema":SCHEMA,"candidate":CANDIDATE_ID,"dependency":PARENT,"gate":GATE,"seeds":SEEDS,
       "backend":probe()["version"],"observer_policy_sha256":policy_digest(),"candidate_source_sha256":hashlib.sha256(Path(__file__).with_name("selector.py").read_bytes()).hexdigest(),
       "font_sha256":[hashlib.sha256(Path(f).read_bytes()).hexdigest() for f in fonts],"tade":t,
       "splits":splits,"summaries":summaries,"production_authorized":False}
    f=flowcert(e);return {"evidence":e,"flowcert":f,"decision":decision(summaries,t,f),"production_authorized":False}

def check_result(r):
    e=r["evidence"]
    if e["schema"]!=SCHEMA or e["candidate"]!=CANDIDATE_ID or e["dependency"]!=PARENT or e["gate"]!=GATE or e["seeds"]!=SEEDS or e["production_authorized"] is not False or r["production_authorized"] is not False:raise ValueError("invalid contract")
    if set(e["splits"])!=set(SEEDS):raise ValueError("split mismatch")
    ids=[]
    for split,rows in e["splits"].items():
        for row in rows:
            if not row["id"].startswith(split+"-"):raise ValueError("split id mismatch")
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
    if not any(x["result"]["evidence"]["candidate"]==PARENT and x["result"]["decision"]=="SYNTHETIC_GATE_PASS" for x in prior["records"]):raise ValueError("qualifying predecessor required")
    result=evaluate(a.fonts);reg=append(prior,result)
    with a.out.open("x",encoding="utf8") as f:json.dump(reg,f,indent=2,ensure_ascii=False)
    print(json.dumps({"decision":result["decision"],"summary":result["evidence"]["summaries"],"head":verify_registry(reg)},indent=2))
if __name__=="__main__":main()
