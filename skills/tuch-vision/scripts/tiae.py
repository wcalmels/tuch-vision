"""TUCH Independent Audit Engine: bounded, declarative, stdlib-only audit kernel."""
from __future__ import annotations
import argparse, hashlib, json, re
from decimal import Decimal, localcontext
from pathlib import Path

VERSION="0.18.0"
MAX_JSON=8*1024*1024
MAX_SOURCE=50*1024*1024
MAX_TOTAL=250*1024*1024
ID=re.compile(r"[A-Za-z0-9_.:-]{1,100}\Z")
SHA=re.compile(r"[0-9a-f]{64}\Z")
NUMBER=re.compile(r"-?[0-9]{1,14}(?:\.[0-9]{1,6})?\Z")
# Units interpreted by an explicit dimensional vocabulary, no conversion.
QTY={"t","kg","m3","unit","trip","hour"}
CUR={"CLP","USD","EUR"}
OPS={"eq":2,"lte":2,"sum_eq":None,"mul_eq":3}
def require(cond,msg):
    if not cond:raise ValueError(msg)
def identifier(x):
    require(isinstance(x,str) and ID.fullmatch(x),"invalid identifier");return x
def sha(x):
    require(isinstance(x,str) and SHA.fullmatch(x),"invalid sha256");return x
def canonical(obj):return json.dumps(obj,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False).encode()
def digest(obj):return hashlib.sha256(canonical(obj)).hexdigest()
def keys(obj,expected):
    require(isinstance(obj,dict) and set(obj)==set(expected),"unexpected schema fields")
def path_in(root,value,exists=True):
    require(isinstance(value,str) and bool(value),"invalid path")
    p=Path(value);p=p if p.is_absolute() else root/p
    # Reject traversal and symlinks, including inside the project.
    require(".." not in p.parts,"path traversal")
    for part in (p,*p.parents):
        if part==root:break
        require(not part.is_symlink(),"symlink rejected")
    r=p.resolve(strict=exists);require(r.is_relative_to(root),"path outside project");return r
def read_json(root,value):
    p=path_in(root,value);require(p.is_file() and p.stat().st_size<=MAX_JSON,"JSON budget")
    def unique(pairs):
        result={}
        for k,v in pairs:
            require(k not in result,"duplicate JSON key");result[k]=v
        return result
    return json.loads(p.read_text(encoding="utf8"),object_pairs_hook=unique,parse_constant=lambda _: (_ for _ in ()).throw(ValueError("nonfinite JSON")))
def hash_file(p):
    h=hashlib.sha256()
    with p.open("rb") as f:
        for b in iter(lambda:f.read(65536),b""):h.update(b)
    return h.hexdigest()

def typed(value,kind,unit):
    require(isinstance(value,str),"claim value must be string")
    if kind=="text":
        require(unit is None and 0<len(value)<=200 and not any(ord(c)<32 for c in value),"text type")
        return value
    require(kind=="decimal" and NUMBER.fullmatch(value),"decimal format")
    valid=unit=="scalar" or unit in QTY or unit in CUR or (isinstance(unit,str) and "/" in unit and unit.split("/")[0] in CUR and unit.split("/")[-1] in QTY and unit.count("/")==1)
    require(valid,"unsupported unit")
    v=Decimal(value)
    return format(v.normalize(),"f") if v else "0"

def prepare(root,manifest,pack):
    keys(manifest,("schema","sources","claims"));require(manifest["schema"]=="tiae-evidence/1","manifest schema")
    keys(pack,("schema","pack_id","rules"));require(pack["schema"]=="tiae-rules/1","pack schema");identifier(pack["pack_id"])
    sources={};claims={};by_key={};rules=[];total=0
    require(isinstance(manifest["sources"],list) and 1<=len(manifest["sources"])<=60,"sources limit")
    require(isinstance(manifest["claims"],list) and len(manifest["claims"])<=1000,"claims limit")
    require(isinstance(pack["rules"],list) and 1<=len(pack["rules"])<=200,"rules limit")
    for s in manifest["sources"]:
        keys(s,("id","file","sha256"));i=identifier(s["id"]);expected=sha(s["sha256"])
        require(i not in sources,"duplicate source id")
        p=path_in(root,s["file"],exists=False)
        actual=None;status="missing"
        if p.is_file():
            size=p.stat().st_size;total+=size;require(size<=MAX_SOURCE and total<=MAX_TOTAL,"source byte budget")
            actual=hash_file(p);status="matched" if actual==expected else "mismatch"
        sources[i]={"expected_sha256":expected,"observed_sha256":actual,"status":status}
    for c in manifest["claims"]:
        keys(c,("id","key","value","kind","unit","sources","locator","extractor","state"))
        i=identifier(c["id"]);key=identifier(c["key"]);require(i not in claims,"duplicate claim id")
        require(isinstance(c["sources"],list) and 1<=len(c["sources"])<=5 and all(isinstance(x,str) and x in sources for x in c["sources"]) and len(set(c["sources"]))==len(c["sources"]),"claim source references")
        require(isinstance(c["locator"],str) and 1<=len(c["locator"])<=500 and not any(ord(x)<32 for x in c["locator"]),"locator")
        identifier(c["extractor"]);require(c["state"] in ("observed","unresolved"),"claim state")
        require(c["kind"] in ("decimal","text") and (c["unit"] is None or isinstance(c["unit"],str)),"kind or unit")
        # Missing/unresolved values explicitly use null; never impute.
        value=None if c["state"]=="unresolved" and c["value"] is None else typed(c["value"],c["kind"],c["unit"])
        if c["state"]=="unresolved" and c["value"] is not None:require(value is not None,"invalid unresolved value")
        claims[i]=dict(c,value=value)
        by_key.setdefault(key,[]).append(i);require(len(by_key[key])<=8,"claims per key limit")
    ids=set()
    for r in pack["rules"]:
        keys(r,("id","op","keys","severity"));i=identifier(r["id"]);require(i not in ids,"duplicate rule ID");ids.add(i)
        require(isinstance(r["op"],str) and r["op"] in OPS and r["severity"] in ("info","warning","critical"),"rule operation or severity")
        ks=r["keys"];require(isinstance(ks,list) and 2<=len(ks)<=32,"rule operands")
        for k in ks:identifier(k)
        require(len(ks)==len(set(ks)),"duplicate operand key")
        require((OPS[r["op"]] is None or len(ks)==OPS[r["op"]]),"operand count")
        rules.append(r)
    return sources,claims,by_key,rules

def resolve(key,sources,claims,by_key):
    refs=sorted(by_key.get(key,[]))
    if not refs:return None,"missing_claim",refs
    cs=[claims[i] for i in refs]
    if any(sources[s]["status"]!="matched" for c in cs for s in c["sources"]):return None,"source_integrity_unresolved",refs
    if any(c["state"]!="observed" or c["value"] is None for c in cs):return None,"claim_unresolved",refs
    sig={(c["kind"],c["unit"],c["value"]) for c in cs}
    if len(sig)!=1:return None,"conflicting_claims",refs
    return next(iter(sig)),None,refs

def evaluate(rule,sources,claims,by_key):
    rs=[resolve(k,sources,claims,by_key) for k in rule["keys"]]
    refs={k:v[2] for k,v in zip(rule["keys"],rs)}
    issues={k:v[1] for k,v in zip(rule["keys"],rs) if v[1]}
    out={"id":rule["id"],"op":rule["op"],"severity":rule["severity"],"keys":rule["keys"],"claim_refs":refs}
    if issues:return out|{"status":"ABSTAIN","reasons":issues}
    vals=[x[0] for x in rs];kinds=[x[0] for x in vals];units=[x[1] for x in vals];v=[x[2] for x in vals]
    op=rule["op"];compatible=False;ok=False
    with localcontext() as ctx:
        ctx.prec=60
        if op=="eq":
            compatible=len(set(zip(kinds,units)))==1
            if compatible:ok=v[0]==v[1]
        elif op in ("lte","sum_eq"):
            compatible=all(k=="decimal" for k in kinds) and len(set(units))==1
            if compatible:
                d=list(map(Decimal,v));ok=d[0]<=d[1] if op=="lte" else sum(d[:-1])==d[-1]
        elif op=="mul_eq":
            compatible=all(k=="decimal" for k in kinds) and ((units[0]=="scalar" and units[1]==units[2]) or (units[1]=="scalar" and units[0]==units[2]) or (units[0] in QTY and units[2] in CUR and units[1]==units[2]+"/"+units[0]) or (units[1] in QTY and units[2] in CUR and units[0]==units[2]+"/"+units[1]))
            if compatible:ok=Decimal(v[0])*Decimal(v[1])==Decimal(v[2])
    if not compatible:return out|{"status":"ABSTAIN","reasons":{"rule":"incompatible_types_or_units"}}
    return out|{"status":"PASS" if ok else "FAIL","reasons":{} if ok else {"rule":"assertion_false"},"operands":[{"kind":k,"unit":u,"value":n} for k,u,n in vals]}

def run(root,manifest,pack,engines=False):
    sources,claims,by_key,rules=prepare(root,manifest,pack)
    findings=[evaluate(r,sources,claims,by_key) for r in rules]
    edges=[{"from":"source:"+s,"to":"claim:"+i,"relation":"declared_provenance"} for i,c in sorted(claims.items()) for s in sorted(c["sources"])]
    edges += [{"from":"claim:"+i,"to":"rule:"+r["id"],"relation":"operand"} for r in findings for key in r["keys"] for i in r["claim_refs"][key]]
    counts={k:sum(x["status"]==k for x in findings) for k in ("PASS","FAIL","ABSTAIN")}
    body={"schema":"tiae-audit-report/1","engine_version":VERSION,"manifest_sha256":digest(manifest),"rule_pack_sha256":digest(pack),"pack_id":pack["pack_id"],"source_states":sources,"claims":claims,"findings":findings,"graph":{"nodes":["source:"+s for s in sorted(sources)]+["claim:"+c for c in sorted(claims)]+["rule:"+r["id"] for r in rules],"edges":edges},"counts":counts,"production_authorized":False,"human_review_required":True,"scope":"rules evaluate declared extracted claims only; source hash verifies bytes, not semantic truth, authorship, authenticity or completeness"}
    if engines:
        from engines import flowcert,tade
        evidence={"report_sha256":digest(body),"counts":counts}
        body["engines"]={"flowcert":flowcert(evidence),"tade":tade(bool(counts["FAIL"] or counts["ABSTAIN"]),"tiae"),"phics":{"status":"not_applicable","reason":"no_validated_audit_baseline"}}
    return {"body":body,"receipt_sha256":digest(body)}

def verify(report,expected=None):
    keys(report,("body","receipt_sha256"));sha(report["receipt_sha256"])
    if expected is not None:sha(expected)
    actual=digest(report["body"])
    return {"digest_valid":actual==report["receipt_sha256"],"matches_external_anchor":None if expected is None else actual==expected,"computed_sha256":actual,"authenticity_verified":False}

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest="cmd",required=True)
    a=sub.add_parser("run");a.add_argument("--project",required=True);a.add_argument("--manifest",required=True);a.add_argument("--rules",required=True);a.add_argument("--out",required=True);a.add_argument("--engines",action="store_true")
    q=sub.add_parser("verify");q.add_argument("--project",required=True);q.add_argument("--report",required=True);q.add_argument("--expected")
    a=p.parse_args(argv)
    try:
        root=Path(a.project).resolve(strict=True);require(root.is_dir(),"project required")
        if a.cmd=="verify":
            r=verify(read_json(root,a.report),a.expected);print(json.dumps(r));return 0 if r["digest_valid"] and r["matches_external_anchor"] is not False else 1
        out=path_in(root,a.out,False);require(not out.exists() and out.suffix==".json" and out.parent.is_dir(),"new JSON output required")
        r=run(root,read_json(root,a.manifest),read_json(root,a.rules),a.engines)
        encoded=canonical(r);require(len(encoded)<=MAX_JSON,"report size budget")
        with out.open("x",encoding="utf8") as f:f.write(encoded.decode("utf8"))
        print(json.dumps({"counts":r["body"]["counts"],"receipt_sha256":r["receipt_sha256"]}));return 0
    except Exception as e:print(json.dumps({"status":"error","type":type(e).__name__}));return 2
if __name__=="__main__":raise SystemExit(main())
