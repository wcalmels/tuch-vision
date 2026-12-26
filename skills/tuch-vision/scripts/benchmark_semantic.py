"""Synthetic controlled tables, cumulative reconciliation and non-promoted OCR replay."""
import json,tempfile,sys,time
from pathlib import Path
from semantic import parse_table,reconcile,shadow_image,run
from docintel import parse
from benchmark_docintel import fixtures,ORDER_EXPECT

def table(kind,ident,rows,*,ref="PO-1",party="Example Co",currency="CLP",lang="eng",aligned=False,net=None,tax="0",total=None):
    from decimal import Decimal
    es=lang=="spa";sep="  " if aligned else " | "
    h={"order":"Orden de compra" if es else "Purchase order","invoice":"Factura" if es else "Invoice","dispatch":"Guía de despacho" if es else "Dispatch note"}[kind]
    labels=["Identificador","Referencia orden","Contraparte","Moneda","Monto neto","Monto impuesto","Monto total"] if es else ["Document ID","Order reference","Counterparty","Currency","Net amount","Tax amount","Total amount"]
    lines=[h,labels[0]+": "+ident,labels[2]+": "+party]
    if kind!="order":lines.append(labels[1]+": "+ref)
    if kind!="dispatch":
        n=net if net is not None else str(sum(Decimal(r[4].replace(",",".")) for r in rows))
        if es:n=n.replace(".",",")
        lines += [labels[3]+": "+currency,labels[4]+": "+n]
        if kind=="invoice":
            t=total if total is not None else str(Decimal(n.replace(",","."))+Decimal(tax.replace(",",".")))
            if es:t=t.replace(".",",")
            lines += [labels[5]+": "+tax,labels[6]+": "+t]
    heads=["Código","Cantidad","Unidad","Precio unitario","Monto neto"] if es else ["SKU","Quantity","Unit","Unit price","Net amount"]
    if kind=="dispatch":heads=heads[:3]
    return "\n".join(lines+["Partidas:" if es else "Items:",sep.join(heads)]+[sep.join(r) for r in rows]+["Fin partidas" if es else "End items"])
O=[("SALT","28","t","3000","84000"),("SEAL","2","unit","1000","2000")]
D=[("SALT","14","t"),("SEAL","1","unit")]
I=[("SALT","14","t","3000","42000"),("SEAL","1","unit","1000","1000")]
def baseline():
    return parse_table(table("order","PO-1",O),"eng")
def dispatch(id="D-1",rows=D,**kw):return parse_table(table("dispatch",id,rows,**kw),"eng")
def invoice(id="I-1",rows=I,**kw):return parse_table(table("invoice",id,rows,**kw),"eng")
def benchmark(engines=False):
    o=baseline();cases=[]
    def record(id,r,status,issue=None,check=True):
        cases.append({"id":id,"expected":status,"actual":r["status"],"expected_issue":issue,"issues":r["issues"],"outcome":"pass" if r["status"]==status and (issue is None or issue in r["issues"]) and check else "fail"})
    record("order-two-items",o,"checks_passed",check=o["items"].get("SALT",{}).get("quantity")=="28" and len(o["items"])==2)
    record("aligned-spanish",parse_table(table("order","PO-S",O,lang="spa",aligned=True),"spa"),"checks_passed")
    record("row-arithmetic",parse_table(table("order","PO-1",[("SALT","28","t","3000","83999")]),"eng"),"review","line_arithmetic_mismatch")
    record("net-sum",parse_table(table("order","PO-1",O,net="86001"),"eng"),"review","net_sum_mismatch")
    record("duplicate-sku",parse_table(table("order","PO-1",O+O[:1]),"eng"),"review","duplicate_sku")
    record("invalid-zero",parse_table(table("order","PO-1",[("SALT","0","t","3000","0")]),"eng"),"review","invalid_row")
    record("unclosed-table",parse_table(table("order","PO-1",O).replace("End items",""),"eng"),"review","unclosed_or_missing_table")
    record("tax-total",invoice(total="1"),"review","total_arithmetic_mismatch")
    record("partial",reconcile(o,[dispatch(),invoice()],"open"),"partial",check=reconcile(o,[dispatch(),invoice()],"open")["ledger"]["SALT"]["remaining_invoice"]=="14")
    record("closed-complete",reconcile(o,[dispatch(),dispatch("D-2"),invoice(),invoice("I-2")],"closed"),"balanced")
    record("closure-incomplete",reconcile(o,[dispatch(),invoice()],"closed"),"review","closure_incomplete")
    record("oversupply",reconcile(o,[dispatch(rows=[("SALT","29","t")])],"open"),"review","over_dispatch")
    record("overinvoice",reconcile(o,[invoice(rows=[("SALT","29","t","3000","87000")])],"open"),"review","over_invoice")
    record("invoice-before-dispatch",reconcile(o,[invoice()],"open"),"review","invoice_exceeds_dispatch")
    record("wrong-unit",reconcile(o,[dispatch(rows=[("SALT","14","kg")])],"open"),"review","unit_mismatch")
    record("unknown-sku",reconcile(o,[dispatch(rows=[("UNKNOWN","14","t")])],"open"),"review","unknown_sku")
    record("wrong-price",reconcile(o,[invoice(rows=[("SALT","14","t","3100","43400")])],"open"),"review","unit_price_mismatch")
    record("wrong-currency",reconcile(o,[invoice(currency="USD")],"open"),"review","currency_mismatch")
    record("wrong-reference",reconcile(o,[dispatch(ref="PO-X")],"open"),"review","reference_or_party_mismatch")
    record("duplicate-identity",reconcile(o,[dispatch(),dispatch()],"open"),"review","duplicate_document_identity")
    with tempfile.TemporaryDirectory() as d:
        root=Path(d)
        from reportlab.pdfgen import canvas
        txt=table("order","PO-PDF",O,aligned=True)
        pdf=root/"order.pdf";c=canvas.Canvas(str(pdf),pagesize=(650,440));c.setFont("Courier",12)
        for j,line in enumerate(txt.splitlines()):c.drawString(20,410-j*22,line)
        c.save()
        for id,kind,rows in [("d","dispatch",D),("i","invoice",I)]:
            (root/(id+".txt")).write_text(table(kind,id,rows,ref="PO-PDF"),encoding="utf8")
        manifest={"schema":"vision-semantic/1","documents":[{"id":id,"file":f,"language":"eng"} for id,f in [("p","order.pdf"),("d","d.txt"),("i","i.txt")]],"groups":[{"order":"p","children":["d","i"],"closure":"open"}]}
        (root/"m.json").write_text(json.dumps(manifest));r=run(root,"m.json",engines=engines)
        record("pdf-table-pipeline",r["documents"]["p"],"checks_passed")
        record("pdf-ledger-pipeline",r["groups"][0],"partial")
        # separate historical fixtures, unchanged from V0.15
        old=root/"replay";old.mkdir();fixtures(old)
        replay=[]
        for id in ("ocr_en","ocr_degraded","ocr_es"):
            lang="spa" if id=="ocr_es" else "eng";t=time.perf_counter()
            s=shadow_image(old/(id+".png"),lang,parse)
            def quality(q):return None if q is None else {"status":q["status"],"matched_fields":sum(q["fields"].get(k)==v for k,v in ORDER_EXPECT.items()),"total_fields":len(ORDER_EXPECT),"issues":q["issues"]}
            replay.append({"id":id,"status":s["status"],"baseline":quality(s.get("baseline")),"routes":[{"psm":x["psm"],"quality":quality(x["result"])} for x in s.get("routes",[])],"candidate":quality(s.get("candidate")),"seconds":round(time.perf_counter()-t,4)})
    return {"scope":"controlled synthetic tables and historical OCR replay; no real documents","cases":cases,"counts":{s:sum(c["outcome"]==s for c in cases) for s in ("pass","fail")},"ocr_replay":replay,"engines":r.get("engines"),"production_authorized":False}
if __name__=="__main__":
    r=benchmark("--engines" in sys.argv);Path(sys.argv[1]).write_text(json.dumps(r,indent=2,ensure_ascii=False));print(r["counts"]);print(json.dumps(r["ocr_replay"],indent=2))
