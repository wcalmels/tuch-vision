"""Bounded bilingual structured-document checks; not legal, financial or semantic certification."""
from __future__ import annotations
import argparse, hashlib, json, re, subprocess, unicodedata
from pathlib import Path
from decimal import Decimal
from audit import inside, file_limit, image_limit
from ocr_local import probe, recognize

TYPES={"invoice":"invoice","factura":"invoice","purchase order":"order","orden de compra":"order",
       "dispatch note":"dispatch","guia de despacho":"dispatch","contract":"contract","contrato":"contract",
       "technical report":"technical","informe tecnico":"technical"}
LABELS={
 "document id":"id","identificador":"id","order reference":"order_ref","referencia orden":"order_ref",
 "counterparty":"counterparty","contraparte":"counterparty","quantity":"quantity","cantidad":"quantity",
 "unit":"unit","unidad":"unit","unit price":"unit_price","precio unitario":"unit_price",
 "currency":"currency","moneda":"currency","net amount":"net","monto neto":"net",
 "tax amount":"tax","monto impuesto":"tax","total amount":"total","monto total":"total",
 "subject":"subject","asunto":"subject","date":"date","fecha":"date"}
REQUIRED={"invoice":("id","order_ref","counterparty","quantity","unit","unit_price","currency","net","tax","total"),
          "order":("id","counterparty","quantity","unit","unit_price","currency","net"),
          "dispatch":("id","order_ref","counterparty","quantity","unit"),
          "contract":("id","counterparty","subject","date"),"technical":("id","subject","date")}
NUM={"quantity","unit_price","net","tax","total"}
EXT={".txt",".pdf",".png",".jpg",".jpeg",".webp",".bmp"}
def norm(s):
    return " ".join("".join(c for c in unicodedata.normalize("NFKD",s.casefold()) if not unicodedata.combining(c)).split())
def parse_value(field,value,lang):
    value=value.strip()
    if field in NUM:
        sep="." if lang=="eng" else ","
        if not re.fullmatch(r"[0-9]{1,12}(?:"+re.escape(sep)+r"[0-9]{1,4})?",value):raise ValueError("ambiguous_number")
        return format(Decimal(value.replace(sep,".")),"f")
    if field=="currency":
        if value not in {"CLP","USD","EUR"}:raise ValueError("unsupported_currency")
    elif field=="unit":
        if value not in {"kg","t","m3","unit","units","unidad","unidades"}:raise ValueError("unsupported_unit")
        if value in {"units","unidad","unidades"}:value="unit"
    elif field in {"id","order_ref"}:
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,48}",value):raise ValueError("ambiguous_identifier")
    elif field=="date":
        from datetime import date
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}",value):raise ValueError("invalid_date")
        date.fromisoformat(value)
    elif not value or len(value)>120 or any(ord(c)<32 for c in value):raise ValueError("invalid_text_field")
    return value

def parse(text,lang):
    if lang not in ("eng","spa"):raise ValueError("unsupported language")
    lines=[x.strip() for x in text.splitlines() if x.strip()]
    kind=TYPES.get(norm(lines[0])) if lines else None
    if not kind:return {"type":None,"fields":{},"issues":["unknown_type"],"status":"review"}
    fields={};issues=[];seen=set()
    for line in lines[1:]:
        label,sep,val=line.partition(":")
        key=LABELS.get(norm(label)) if sep else None
        if key is None:
            issues.append("unrecognized_line");continue
        if key not in REQUIRED[kind]:
            issues.append("unexpected:"+key);continue
        if key in seen:
            fields.pop(key,None);issues.append("duplicate:"+key);continue
        seen.add(key)
        try:fields[key]=parse_value(key,val,lang)
        except ValueError:issues.append("invalid:"+key)
    for key in REQUIRED[kind]:
        if key not in fields:issues.append("missing:"+key)
    def d(k):return Decimal(fields[k])
    if kind in ("invoice","order") and all(k in fields for k in ("quantity","unit_price","net")):
        if d("quantity")*d("unit_price")!=d("net"):issues.append("net_arithmetic_mismatch")
    if kind=="invoice" and all(k in fields for k in ("net","tax","total")):
        if d("net")+d("tax")!=d("total"):issues.append("total_arithmetic_mismatch")
    return {"type":kind,"fields":fields,"issues":sorted(set(issues)),"status":"review" if issues else "checks_passed"}

def match(order,other):
    # Explicit operator-declared full-order relation, never infer links from resemblance.
    if order["type"]!="order" or other["type"] not in ("invoice","dispatch"):
        return {"status":"review","issues":["unsupported_pair"]}
    if order["status"]!="checks_passed" or other["status"]!="checks_passed":
        return {"status":"review","issues":["unresolved_document"]}
    a,b=order["fields"],other["fields"]
    checks=[("order_reference",a["id"]==b["order_ref"]),
            ("counterparty",norm(a["counterparty"])==norm(b["counterparty"])),
            ("unit",a["unit"]==b["unit"]),("quantity",Decimal(a["quantity"])==Decimal(b["quantity"]))]
    if other["type"]=="invoice":
        checks += [("currency",a["currency"]==b["currency"]),
                   ("unit_price",Decimal(a["unit_price"])==Decimal(b["unit_price"])),
                   ("net",Decimal(a["net"])==Decimal(b["net"]))]
    issues=[name+"_mismatch" for name,ok in checks if not ok]
    return {"status":"review" if issues else "checks_passed","issues":issues}

def extract(p,lang,ocr=False):
    if p.suffix.lower()==".txt":
        if p.stat().st_size>65536:raise ValueError("text budget")
        return p.read_text(encoding="utf8"),"text"
    if p.suffix.lower()==".pdf":
        if p.stat().st_size>10*1024*1024:raise ValueError("PDF budget")
        info=subprocess.run(["pdfinfo",str(p)],capture_output=True,text=True,timeout=15,check=True,env=__import__("os").environ|{"LC_ALL":"C"}).stdout
        m=re.search(r"^Pages:\s+(\d+)\s*$",info,re.M)
        if not m or not 1<=int(m[1])<=5:raise ValueError("PDF page budget")
        result=subprocess.run(["pdftotext","-layout","-enc","UTF-8",str(p),"-"],capture_output=True,timeout=20,check=True).stdout
        if len(result)>65536 or not result.strip():raise ValueError("PDF text absent or oversized; render authorized page separately")
        return result.decode("utf8"),"pdf_text"
    if not ocr:raise ValueError("image OCR requires explicit opt-in")
    image_limit(p)
    if lang not in probe()["languages"]:raise ValueError("language model unavailable")
    out=recognize(p,lang)
    if len(out.encode())>65536:raise ValueError("OCR text budget")
    return out,"native_ocr"

def run(root,manifest,ocr=False,engines=False):
    p=inside(root,manifest);file_limit(p)
    if p.stat().st_size>65536:raise ValueError("manifest budget")
    m=json.loads(p.read_text(encoding="utf8"))
    if not isinstance(m,dict) or set(m)!={"schema","documents","links"} or m["schema"]!="vision-docintel/1":raise ValueError("manifest schema")
    if not isinstance(m["documents"],list) or not 1<=len(m["documents"])<=30 or not isinstance(m["links"],list) or len(m["links"])>30:raise ValueError("manifest bounds")
    docs={};paths=set();prepared=[];total=0
    for row in m["documents"]:
        if not isinstance(row,dict) or set(row)!={"id","file","language"}:raise ValueError("document schema")
        ident=row["id"]
        if not isinstance(ident,str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,48}",ident) or ident in docs:raise ValueError("document id")
        if row["language"] not in ("eng","spa"):raise ValueError("language")
        path=inside(root,row["file"]);file_limit(path)
        if path.suffix.lower() not in EXT or path in paths:raise ValueError("duplicate path or unsupported file")
        total+=path.stat().st_size
        if total>100*1024*1024:raise ValueError("aggregate bytes")
        paths.add(path);docs[ident]=None;prepared.append((ident,path,row["language"]))
    seen=set()
    for link in m["links"]:
        if not isinstance(link,dict) or set(link)!={"order","document","relation"} or link["relation"]!="full_order" or link["order"] not in docs or link["document"] not in docs or link["order"]==link["document"]:raise ValueError("invalid link")
        pair=(link["order"],link["document"])
        if pair in seen:raise ValueError("duplicate link")
        seen.add(pair)
    for ident,path,lang in prepared:
        try:
            raw,method=extract(path,lang,ocr)
            r=parse(raw,lang)
            # OCR output is never cleared for automatic use, even if checks match.
            r.update({"method":method,"human_review_required":True})
        except (OSError,ValueError,RuntimeError,subprocess.SubprocessError,UnicodeError) as exc:
            r={"type":None,"fields":{},"status":"blocked","issues":["extraction_unavailable"],"error_type":type(exc).__name__,"human_review_required":True}
        docs[ident]=r
    links=[dict(link,**match(docs[link["order"]],docs[link["document"]])) for link in m["links"]]
    # Multiple purported full documents of one kind for same order: require manual reconciliation.
    for link in links:
        kind=docs[link["document"]]["type"]
        if sum(x["document"]==link["document"] for x in links)>1:
            link["status"]="review";link["issues"].append("document_linked_to_multiple_orders")
        if sum(x["order"]==link["order"] and docs[x["document"]]["type"]==kind for x in links)>1:
            link["status"]="review";link["issues"].append("multiple_full_documents")
    report={"schema":"vision-docintel-result/1","documents":docs,"links":links,"production_authorized":False,
            "scope":"explicit labeled fields and full-order checks only; no legal validity, tax-rate, charts or semantic verification"}
    if engines:
        from engines import flowcert,tade
        summary={"document_count":len(docs),"link_count":len(links),"review_count":sum(v["status"]!="checks_passed" for v in docs.values())+sum(x["status"]!="checks_passed" for x in links)}
        # Hash report locally, only digest and counts passed to explicitly authorized engines.
        evidence=summary|{"report_sha256":hashlib.sha256(json.dumps(report,sort_keys=True,ensure_ascii=False).encode()).hexdigest()}
        report["engines"]={"flowcert":flowcert(evidence),"tade":tade(summary["review_count"]>0,"docintel"),
                           "phics":{"status":"not_applicable","reason":"no_validated_commercial_baseline"}}
    return report

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--project",required=True);p.add_argument("--manifest",required=True);p.add_argument("--out",required=True)
    p.add_argument("--ocr",action="store_true");p.add_argument("--engines",action="store_true")
    a=p.parse_args(argv)
    try:
        root=Path(a.project).resolve(strict=True);out=inside(root,a.out,exists=False)
        if not root.is_dir() or out.exists() or out.suffix.lower()!=".json" or not out.parent.is_dir():raise ValueError("new local JSON required")
        result=run(root,a.manifest,a.ocr,a.engines)
        with out.open("x",encoding="utf8") as f:json.dump(result,f,ensure_ascii=False,indent=2)
        print("Report written; human review required");return 0
    except Exception as exc:
        print(json.dumps({"status":"error","type":type(exc).__name__}));return 2
if __name__=="__main__":raise SystemExit(main())
