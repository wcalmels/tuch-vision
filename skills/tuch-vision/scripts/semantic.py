"""Explicit line-item tables and partial-order ledger. Local, bounded, review-only."""
from __future__ import annotations
import argparse, hashlib, json, re, subprocess, tempfile
from decimal import Decimal, localcontext
from pathlib import Path
from audit import inside, file_limit, image_limit
from docintel import TYPES, LABELS, norm, parse_value, extract, EXT, parse
from ocr_local import probe, recognize

META={"order":("id","counterparty","currency","net"),"invoice":("id","order_ref","counterparty","currency","net","tax","total"),"dispatch":("id","order_ref","counterparty")}
HEAD={"sku":"sku","codigo":"sku","quantity":"quantity","cantidad":"quantity","unit":"unit","unidad":"unit","unit price":"unit_price","precio unitario":"unit_price","net amount":"net","monto neto":"net"}
COLS={"order":("sku","quantity","unit","unit_price","net"),"invoice":("sku","quantity","unit","unit_price","net"),"dispatch":("sku","quantity","unit")}
START={"items","items:","partidas","partidas:"}; END={"end items","fin partidas"}
MAX_ROWS=100

def cells(s,mode):
    return [v.strip() for v in (s.split("|") if mode=="pipe" else re.split(r"\s{2,}",s.strip()))]

def parse_table(text,lang):
    if lang not in ("eng","spa"):raise ValueError("language")
    lines=[(i,l.strip()) for i,l in enumerate(text.splitlines(),1) if l.strip()]
    kind=TYPES.get(norm(lines[0][1])) if lines else None
    if kind not in META:return {"type":kind,"fields":{},"items":{},"issues":["unsupported_table_type"],"status":"review","evidence":{}}
    fields={};items={};evidence={};issues=[];seen=set();sku_seen=set();state="before";mode=None;header=None;rows=0
    with localcontext() as ctx:
        ctx.prec=48
        for i,line in lines[1:]:
            if norm(line) in START:
                if state!="before":issues.append("duplicate_table")
                else:state="header"
                continue
            if norm(line) in END:
                if state!="rows":issues.append("unexpected_table_end")
                else:state="after"
                continue
            if state=="header":
                mode="pipe" if "|" in line else "aligned"
                header=tuple(HEAD.get(norm(x)) for x in cells(line,mode))
                if header!=COLS[kind]:issues.append("unsupported_table_header")
                state="rows";continue
            if state=="rows":
                rows+=1
                if rows>MAX_ROWS:issues.append("row_budget_exceeded");break
                parts=cells(line,mode)
                if header!=COLS[kind] or len(parts)!=len(COLS[kind]):issues.append("malformed_row");continue
                try:
                    sku=parse_value("id",parts[0],lang)
                    if sku in sku_seen:
                        items.pop(sku,None);issues.append("duplicate_sku");continue
                    sku_seen.add(sku)
                    item={k:parse_value(k,v,lang) for k,v in zip(COLS[kind][1:],parts[1:])}
                    if Decimal(item["quantity"])<=0:raise ValueError("nonpositive quantity")
                    if kind!="dispatch" and Decimal(item["quantity"])*Decimal(item["unit_price"])!=Decimal(item["net"]):issues.append("line_arithmetic_mismatch")
                    items[sku]=item;evidence["item:"+sku]=i
                except ValueError:issues.append("invalid_row")
                continue
            label,sep,val=line.partition(":");key=LABELS.get(norm(label)) if sep else None
            if key not in META[kind]:issues.append("unrecognized_metadata");continue
            if key in seen:fields.pop(key,None);issues.append("duplicate_metadata:"+key);continue
            seen.add(key)
            try:fields[key]=parse_value(key,val,lang);evidence["field:"+key]=i
            except ValueError:issues.append("invalid_metadata:"+key)
        if state!="after":issues.append("unclosed_or_missing_table")
        if not items:issues.append("no_items")
        for k in META[kind]:
            if k not in fields:issues.append("missing:"+k)
        if kind!="dispatch" and "net" in fields and sum(Decimal(v["net"]) for v in items.values())!=Decimal(fields["net"]):issues.append("net_sum_mismatch")
        if kind=="invoice" and all(k in fields for k in ("net","tax","total")) and Decimal(fields["net"])+Decimal(fields["tax"])!=Decimal(fields["total"]):issues.append("total_arithmetic_mismatch")
    return {"type":kind,"fields":fields,"items":items,"evidence":evidence,"issues":sorted(set(issues)),"status":"review" if issues else "checks_passed"}

def reconcile(order,children,closure):
    issues=[];ledger={};states=[]
    if order["type"]!="order" or order["status"]!="checks_passed":
        return {"status":"review","issues":["unresolved_order"],"ledger":{}}
    a=order["fields"]
    with localcontext() as ctx:
        ctx.prec=48
        for sku,row in order["items"].items():ledger[sku]={"ordered":Decimal(row["quantity"]),"dispatched":Decimal(0),"invoiced":Decimal(0),"unit":row["unit"]}
        identities=set()
        for doc in children:
            if doc["type"] not in ("invoice","dispatch") or doc["status"]!="checks_passed":issues.append("unresolved_child");continue
            b=doc["fields"];kind=doc["type"];identity=(kind,b["id"])
            if identity in identities:issues.append("duplicate_document_identity");continue
            identities.add(identity)
            if b["order_ref"]!=a["id"] or norm(b["counterparty"])!=norm(a["counterparty"]):issues.append("reference_or_party_mismatch");continue
            if kind=="invoice" and b["currency"]!=a["currency"]:issues.append("currency_mismatch");continue
            for sku,item in doc["items"].items():
                if sku not in ledger:issues.append("unknown_sku");continue
                orig=order["items"][sku]
                if item["unit"]!=orig["unit"]:issues.append("unit_mismatch");continue
                if kind=="invoice" and Decimal(item["unit_price"])!=Decimal(orig["unit_price"]):issues.append("unit_price_mismatch");continue
                ledger[sku]["dispatched" if kind=="dispatch" else "invoiced"]+=Decimal(item["quantity"])
        for row in ledger.values():
            if row["dispatched"]>row["ordered"]:issues.append("over_dispatch")
            if row["invoiced"]>row["ordered"]:issues.append("over_invoice")
            if row["invoiced"]>row["dispatched"]:issues.append("invoice_exceeds_dispatch")
            row["remaining_dispatch"]=row["ordered"]-row["dispatched"]
            row["remaining_invoice"]=row["ordered"]-row["invoiced"]
            states.append(row["remaining_dispatch"]==row["remaining_invoice"]==0)
        complete=all(states)
        if closure=="closed" and not complete:issues.append("closure_incomplete")
        normalized={sku:{k:format(v,"f") if isinstance(v,Decimal) else v for k,v in row.items()} for sku,row in ledger.items()}
    return {"status":"review" if issues else "balanced" if complete else "partial","issues":sorted(set(issues)),"ledger":normalized,"human_review_required":True}

def shadow_image(path,lang,parser=parse,baseline=None):
    """Keep V0.15 native baseline; compare two fixed alternative segmentations, never replace."""
    if lang!="eng":return {"status":"blocked","reason":"english_shadow_only"}
    image_limit(path)
    if lang not in probe()["languages"]:return {"status":"blocked","reason":"missing_language"}
    baseline=parser(recognize(path,lang),lang) if baseline is None else baseline;routes=[]
    for psm in (4,11):
        try:
            raw=subprocess.run(["tesseract",str(path.resolve()),"stdout","-l",lang,"--psm",str(psm)],capture_output=True,timeout=30,check=True).stdout
            if len(raw)>65536:raise ValueError("OCR budget")
            routes.append({"psm":psm,"result":parser(raw.decode("utf8",errors="replace"),lang)})
        except (ValueError,OSError,subprocess.SubprocessError):routes.append({"psm":psm,"result":None})
    # Exact structural agreement including values; never merge fields.
    rs=[x["result"] for x in routes]
    candidate=None
    if baseline["status"]=="review" and all(x and x["status"]=="checks_passed" for x in rs):
        def sig(x):return (x["type"],x["fields"],x.get("items",{}))
        if sig(rs[0])==sig(rs[1]) and baseline.get("type") in (None,rs[0]["type"]) and all(rs[0]["fields"].get(k)==v for k,v in baseline["fields"].items()) and all(rs[0].get("items",{}).get(k)==v for k,v in baseline.get("items",{}).items()):
            candidate=rs[0]
    return {"status":"suggestion" if candidate else "abstain","baseline":baseline,"routes":routes,"candidate":candidate,"human_review_required":True,"promotion_authorized":False}

def run(root,manifest,ocr=False,engines=False,shadow=False):
    if shadow and not ocr:raise ValueError("shadow requires OCR")
    p=inside(root,manifest);file_limit(p)
    if p.stat().st_size>65536:raise ValueError("manifest budget")
    m=json.loads(p.read_text(encoding="utf8"))
    if set(m)!={"schema","documents","groups"} or m["schema"]!="vision-semantic/1":raise ValueError("schema")
    if not isinstance(m["documents"],list) or not 1<=len(m["documents"])<=30 or not isinstance(m["groups"],list) or len(m["groups"])>15:raise ValueError("manifest limits")
    docs={};paths=set();prepared=[];total=0
    for row in m["documents"]:
        if set(row)!={"id","file","language"}:raise ValueError("document schema")
        ident=row["id"]
        if not isinstance(ident,str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,48}",ident) or ident in docs or row["language"] not in ("eng","spa"):raise ValueError("document id or language")
        path=inside(root,row["file"]);file_limit(path)
        if path.suffix.lower() not in EXT or path in paths:raise ValueError("duplicate path or unsupported file")
        paths.add(path);total+=path.stat().st_size
        if total>100*1024*1024:raise ValueError("aggregate byte budget")
        docs[ident]=None;prepared.append((ident,path,row["language"]))
    used=set()
    for g in m["groups"]:
        if set(g)!={"order","children","closure"} or g["closure"] not in ("open","closed") or not isinstance(g["children"],list) or not g["children"]:raise ValueError("group schema")
        ids=[g["order"]]+g["children"]
        if any(not isinstance(i,str) or i not in docs for i in ids) or len(set(ids))!=len(ids) or used.intersection(ids):raise ValueError("invalid or reused group members")
        used.update(ids)
    for ident,path,lang in prepared:
        try:
            raw,method=extract(path,lang,ocr);r=parse_table(raw,lang)
            r.update({"method":method,"human_review_required":True,"source_sha256":hashlib.sha256(path.read_bytes()).hexdigest()})
            if shadow and method=="native_ocr":
                try:r["ocr_shadow"]=shadow_image(path,lang,parse_table,baseline={k:r[k] for k in ("type","fields","items","evidence","issues","status")})
                except (ValueError,OSError,RuntimeError,subprocess.SubprocessError):r["ocr_shadow"]={"status":"blocked"}
        except (OSError,ValueError,RuntimeError,subprocess.SubprocessError,UnicodeError):
            r={"type":None,"status":"blocked","fields":{},"items":{},"issues":["extraction_unavailable"],"human_review_required":True}
        docs[ident]=r
    # Duplicate commercial identities or bytes across manifest: block affected documents, not double count.
    identities={};hashes={}
    for id,r in docs.items():
        if r["type"] and "id" in r["fields"]:identities.setdefault((r["type"],r["fields"]["id"]),[]).append(id)
        if r.get("source_sha256"):hashes.setdefault(r["source_sha256"],[]).append(id)
    for index,issue in ((identities,"duplicate_document_identity"),(hashes,"duplicate_source_bytes")):
        for ids in index.values():
            if len(ids)>1:
                for id in ids:docs[id]["issues"].append(issue);docs[id]["status"]="review"
    groups=[dict(g,**reconcile(docs[g["order"]],[docs[i] for i in g["children"]],g["closure"])) for g in m["groups"]]
    report={"schema":"vision-semantic-result/1","documents":docs,"groups":groups,"unlinked":sorted(set(docs)-used),"production_authorized":False,"scope":"explicit line-item table and declared partial reconciliation; no authenticity, tax or payment authorization"}
    if engines:
        from engines import flowcert,tade
        summary={"documents":len(docs),"groups":len(groups),"reviews":sum(r["status"]!="checks_passed" for r in docs.values())+sum(g["status"]=="review" for g in groups)}
        digest=hashlib.sha256(json.dumps(report,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
        report["engines"]={"flowcert":flowcert(summary|{"report_sha256":digest}),"tade":tade(summary["reviews"]>0,"semantic"),"phics":{"status":"not_applicable","reason":"no_validated_commercial_baseline"}}
    return report

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--project",required=True);p.add_argument("--manifest",required=True);p.add_argument("--out",required=True)
    for flag in ("ocr","engines","shadow"):p.add_argument("--"+flag,action="store_true")
    a=p.parse_args(argv)
    try:
        root=Path(a.project).resolve(strict=True);out=inside(root,a.out,exists=False)
        if not root.is_dir() or out.suffix.lower()!=".json" or out.exists() or not out.parent.is_dir():raise ValueError("new JSON required")
        r=run(root,a.manifest,a.ocr,a.engines,a.shadow)
        with out.open("x",encoding="utf8") as f:json.dump(r,f,indent=2,ensure_ascii=False)
        print("Report written; human review required");return 0
    except Exception as exc:
        print(json.dumps({"status":"error","type":type(exc).__name__}));return 2
if __name__=="__main__":raise SystemExit(main())
