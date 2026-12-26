"""Synthetic disjoint-split recovery trial. Real OCR/TADE/FlowCert; no auto-promotion."""
from __future__ import annotations
import argparse,hashlib,json,random,tempfile
from pathlib import Path
from PIL import Image,ImageDraw,ImageFilter,ImageFont
from recovery import recover,CANDIDATE_ID,MAX_EXTRA_CALLS,MIN_CONFIDENCE,merge
from strategy import CANDIDATE_ID as PARENT
from observer import observe,policy_digest,norm
from ocr_local import error_rates,probe
from engines import digest,flowcert,provenance,unavailable

SCHEMA="vision-recovery-evidence/1"
SEEDS={"development":104711,"heldout":104719}
FAMILIES=("clean","faint_header","tiny_header","faint_middle","one_line","skew","mixed_size","graphic")
GATE={"min_cases_each_split":24,"min_improved_each_split":2,"max_worsened_each_split":0,
      "max_extra_calls_per_image":MAX_EXTRA_CALLS,"production_authorized":False}

def corpus(split,fonts,tmp):
    rng=random.Random(SEEDS[split])
    for fam in FAMILIES:
        for j in range(3):
            header=f"Batch {rng.randint(10000,99999)}"
            middle=f"Units {rng.randint(10,999)}"
            body=f"Total {rng.randint(100,999)}.{rng.randint(10,99)} kg"
            lines=[header,body]
            if fam=="faint_middle":lines=[header,middle,body]
            if fam=="one_line":lines=[body]
            bg=248;im=Image.new("L",(860,280),bg);dr=ImageDraw.Draw(im)
            for i,line in enumerate(lines):
                size=26+j*4;fg=20
                if (fam=="faint_header" and i==0) or (fam=="faint_middle" and i==1):fg=[160,190,215][j]
                if fam=="tiny_header" and i==0:size=[9,12,15][j];fg=100
                if fam=="mixed_size" and i==0:size=[11,13,16][j];fg=170
                font=ImageFont.truetype(fonts[(i+j)%len(fonts)],size)
                dr.text((35+i*5,30+i*68),line,fill=fg,font=font)
            if fam=="graphic":
                dr.rectangle((30,175,290,185),fill=100)
            if fam=="skew":im=im.rotate([-6,8,13][j],resample=Image.Resampling.BICUBIC,fillcolor=bg)
            if j==2:im=im.filter(ImageFilter.GaussianBlur(.65))
            path=Path(tmp)/f"{split}-{fam}-{j}.png";im.save(path)
            yield path,fam,"\n".join(lines)

def tade_proposal():
    try:
        import discovery
        record={"id":CANDIDATE_ID,"dependencies":[PARENT],"domain":"Bounded OCR line recovery candidate",
                "tests":["development_ground_truth","heldout_ground_truth","no_worsened_transcriptions","call_budget"],
                "status":"CANDIDATE","production_authorized":False}
        if discovery.candidate_contract(record,{PARENT}) is not True:raise ValueError("candidate rejected")
        return {"status":"executed","scope":"metadata_gate","candidate":record,"module_sha256":provenance(discovery)}
    except Exception as exc:return unavailable(exc)

def summarize(rows):
    if len(rows)<GATE["min_cases_each_split"] or len({r["id"] for r in rows})!=len(rows):raise ValueError("case count")
    out={"n":len(rows),"base_mean_cer":0.0,"candidate_mean_cer":0.0,"improved":0,"equal":0,"worsened":0,
         "exact_base":0,"exact_candidate":0,"suggestions":0,"baseline_calls":0,"extra_calls":0,"max_extra_calls":0}
    for r in rows:
        base=error_rates(r["ground_truth"],r["baseline"])["cer"]
        candidate=error_rates(r["ground_truth"],r["candidate_text"])["cer"]
        if base!=r["base_cer"] or candidate!=r["candidate_cer"]:raise ValueError("CER mismatch")
        c=r["recovery"];calls=c["extra_calls"]
        if type(calls) is not int or not 0<=calls<=MAX_EXTRA_CALLS or calls!=len(c["trace"]):raise ValueError("call count mismatch")
        if c["production_authorized"] is not False:raise ValueError("promotion prohibited")
        if c["status"]=="suggested":
            trace=c["trace"]
            if calls not in (4,6):raise ValueError("invalid consensus trace length")
            lines=[]
            for j in range(0,calls,2):
                x,y=trace[j:j+2]
                if x["band"]!=j//2+1 or y["band"]!=j//2+1 or x["route"]!="contrast_scale2" or y["route"]!="contrast_sharp_scale3" or not all(MIN_CONFIDENCE<=z["confidence"]<=100 for z in (x,y)) or not norm(x["text"]) or norm(x["text"])!=norm(y["text"]) or any(len([ln for ln in z["text"].splitlines() if ln.strip()])!=1 for z in (x,y)):
                    raise ValueError("invalid route consensus")
                lines.append(x["text"].strip())
            if merge(r["baseline"],lines)!=r["candidate_text"]:raise ValueError("trace merge mismatch")
            if c["suggested_text"]!=r["candidate_text"] or merge(r["baseline"],r["candidate_text"].splitlines())!=r["candidate_text"]:raise ValueError("unsafe merge")
        elif c["suggested_text"] is not None or r["candidate_text"]!=r["baseline"]:raise ValueError("abstention mismatch")
        out["base_mean_cer"]+=base;out["candidate_mean_cer"]+=candidate
        out["improved"]+=candidate<base;out["equal"]+=candidate==base;out["worsened"]+=candidate>base
        out["exact_base"]+=base==0;out["exact_candidate"]+=candidate==0;out["suggestions"]+=c["status"]=="suggested"
        out["baseline_calls"]+=r["baseline_calls"];out["extra_calls"]+=calls;out["max_extra_calls"]=max(out["max_extra_calls"],calls)
    out["base_mean_cer"]/=len(rows);out["candidate_mean_cer"]/=len(rows)
    return out

def decision(s,t,f):
    if t.get("status")!="executed" or f.get("status")!="executed":return "INCONCLUSIVE_ENGINE_UNAVAILABLE"
    return "SYNTHETIC_GATE_PASS" if all(x["improved"]>=GATE["min_improved_each_split"] and x["worsened"]<=GATE["max_worsened_each_split"] for x in s.values()) else "REJECTED_BY_GATE"

def evaluate(fonts):
    if len(fonts)!=4 or not all(Path(f).is_file() for f in fonts):raise ValueError("four existing font files required")
    t=tade_proposal();splits={}
    with tempfile.TemporaryDirectory() as tmp:
        for i,split in enumerate(SEEDS):
            rows=[]
            for p,fam,truth in corpus(split,fonts[i*2:i*2+2],tmp):
                base=observe(p,"eng");c=recover(p,"eng",base)
                suggestion=c["suggested_text"] if c["status"]=="suggested" else base["text"]
                rows.append({"id":p.stem,"family":fam,"case_sha256":hashlib.sha256(p.read_bytes()).hexdigest(),
                             "ground_truth":truth,"baseline":base["text"],"candidate_text":suggestion,
                             "base_cer":error_rates(truth,base["text"])["cer"],"candidate_cer":error_rates(truth,suggestion)["cer"],
                             "baseline_calls":len(base["attempts"]),"recovery":c})
            splits[split]=rows
    summaries={k:summarize(v) for k,v in splits.items()}
    e={"schema":SCHEMA,"candidate":CANDIDATE_ID,"dependency":PARENT,"gate":GATE,"seeds":SEEDS,"backend":probe()["version"],
       "observer_policy_sha256":policy_digest(),"candidate_source_sha256":hashlib.sha256(Path(__file__).with_name("recovery.py").read_bytes()).hexdigest(),
       "font_sha256":[hashlib.sha256(Path(f).read_bytes()).hexdigest() for f in fonts],
       "tade":t,"splits":splits,"summaries":summaries,"production_authorized":False}
    f=flowcert(e)
    return {"evidence":e,"flowcert":f,"decision":decision(summaries,t,f),"production_authorized":False}

def check_result(r):
    e=r["evidence"]
    if e["schema"]!=SCHEMA or e["candidate"]!=CANDIDATE_ID or e["dependency"]!=PARENT or e["gate"]!=GATE or e["seeds"]!=SEEDS or e["production_authorized"] is not False or r["production_authorized"] is not False:raise ValueError("invalid contract")
    if set(e["splits"])!=set(SEEDS):raise ValueError("split mismatch")
    ids=[]
    for split,rows in e["splits"].items():
        for row in rows:
            if not row["id"].startswith(split+"-"):raise ValueError("split id mismatch")
            ids.append(row["case_sha256"])
    if len(set(ids))!=len(ids):raise ValueError("duplicate fixtures")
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
    if not any(x["result"]["evidence"]["candidate"]==PARENT and x["result"]["decision"]=="SYNTHETIC_GATE_PASS" for x in prior["records"]):raise ValueError("verified parent candidate required")
    result=evaluate(a.fonts);reg=append(prior,result)
    with a.out.open("x",encoding="utf8") as f:json.dump(reg,f,indent=2,ensure_ascii=False)
    print(json.dumps({"decision":result["decision"],"summary":result["evidence"]["summaries"],"head":verify_registry(reg)},indent=2))
if __name__=="__main__":main()
