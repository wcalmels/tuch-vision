"""Deterministic synthetic fixture benchmark with explicit expectations; no customer documents."""
from __future__ import annotations
import json,tempfile,sys,time,subprocess
from pathlib import Path
from docintel import run
from PIL import Image,ImageFilter

EN=["Purchase order","Document ID: PO-7","Counterparty: Example Co","Quantity: 28","Unit: t","Unit price: 3000","Currency: CLP","Net amount: 84000"]
ES=["Orden de compra","Identificador: PO-7","Contraparte: Example Co","Cantidad: 28","Unidad: t","Precio unitario: 3000","Moneda: CLP","Monto neto: 84000"]
INV=["Invoice","Document ID: IN-8","Order reference: PO-7","Counterparty: Example Co","Quantity: 28","Unit: t","Unit price: 3000","Currency: CLP","Net amount: 84000","Tax amount: 15960","Total amount: 99960"]
DIS=["Dispatch note","Document ID: DN-9","Order reference: PO-7","Counterparty: Example Co","Quantity: 28","Unit: t"]
ORDER_EXPECT={"id":"PO-7","counterparty":"Example Co","quantity":"28","unit":"t","unit_price":"3000","currency":"CLP","net":"84000"}
def fixtures(root):
    from reportlab.pdfgen import canvas
    docs=[];truth={};links=[];linktruth={}
    def add(id,lines,language="eng",fmt="text",status="checks_passed",issue=None,kind=None,fields=None):
        if fmt=="text":
            p=root/(id+".txt");p.write_text("\n".join(lines),encoding="utf8")
        else:
            pdf=root/(id+".pdf");c=canvas.Canvas(str(pdf),pagesize=(480,380));c.setFont("Helvetica",16)
            for i,line in enumerate(lines):c.drawString(25,350-26*i,line)
            c.save();p=pdf
            if fmt.startswith("ocr"):
                subprocess.run(["pdftoppm","-r","150","-png","-singlefile",str(pdf),str(root/id)],check=True,timeout=20,capture_output=True)
                p=root/(id+".png")
                if fmt=="ocr_degraded":
                    with Image.open(p) as image:image.convert("L").rotate(2,fillcolor=255).filter(ImageFilter.GaussianBlur(.7)).save(p)
        docs.append({"id":id,"file":p.name,"language":language})
        truth[id]={"status":status,"issue":issue,"format":fmt,"kind":kind,"fields":fields}
    add("order",EN,kind="order",fields=ORDER_EXPECT)
    add("spanish",ES,"spa",kind="order",fields=ORDER_EXPECT)
    add("invoice",INV,kind="invoice",fields={"id":"IN-8","total":"99960","net":"84000","tax":"15960","order_ref":"PO-7"})
    add("dispatch",DIS,kind="dispatch",fields={"id":"DN-9","quantity":"28","order_ref":"PO-7"})
    add("badnet",EN[:-1]+["Net amount: 84001"],status="review",issue="net_arithmetic_mismatch")
    add("badtotal",INV[:-1]+["Total amount: 99961"],status="review",issue="total_arithmetic_mismatch")
    add("duplicate",EN+["Quantity: 15"],status="review",issue="duplicate:quantity")
    add("grouping",EN[:-1]+["Net amount: 84,000"],status="review",issue="invalid:net")
    add("missing",EN[:-1],status="review",issue="missing:net")
    add("unknown",["Shopping list","Quantity: 28"],status="review",issue="unknown_type")
    add("contract",["Contrato","Identificador: C-8","Contraparte: Example Co","Asunto: Transporte","Fecha: 2026-12-26"],"spa",kind="contract")
    add("report",["Technical report","Document ID: R-1","Subject: Inspection","Date: 2026-12-26"],kind="technical")
    add("invaliddate",["Technical report","Document ID: R-2","Subject: Inspection","Date: 2026-02-30"],status="review",issue="invalid:date")
    add("currency",INV[:7]+["Currency: USD"]+INV[8:],kind="invoice")
    add("wrongref",DIS[:2]+["Order reference: PO-9"]+DIS[3:],kind="dispatch")
    add("pdf_en",EN,fmt="pdf",kind="order",fields=ORDER_EXPECT)
    add("pdf_es",ES,"spa",fmt="pdf",kind="order",fields=ORDER_EXPECT)
    add("ocr_en",EN,fmt="ocr",kind="order",fields=ORDER_EXPECT)
    add("ocr_degraded",EN,fmt="ocr_degraded",kind="order",fields=ORDER_EXPECT)
    add("ocr_es",ES,"spa",fmt="ocr",kind="order",fields=ORDER_EXPECT)
    # Separate orders avoid multiple-full-document condition obscuring single-link tests.
    add("order2",EN);add("order3",EN);add("order4",EN)
    for a,b,expect,issue in [("order","invoice","checks_passed",None),("order","dispatch","checks_passed",None),
                             ("order2","currency","review","currency_mismatch"),("order3","wrongref","review","order_reference_mismatch"),
                             ("order4","badtotal","review","unresolved_document")]:
        links.append({"order":a,"document":b,"relation":"full_order"});linktruth[a+":"+b]=(expect,issue)
    (root/"manifest.json").write_text(json.dumps({"schema":"vision-docintel/1","documents":docs,"links":links}))
    return truth,linktruth

def benchmark():
    from ocr_local import probe
    with tempfile.TemporaryDirectory() as d:
        root=Path(d);truth,lt=fixtures(root);t=time.perf_counter();r=run(root,"manifest.json",ocr=True);elapsed=time.perf_counter()-t
    docs=[]
    for id,exp in truth.items():
        actual=r["documents"][id];blocked=actual["status"]=="blocked"
        fields=exp["fields"] or {}
        match_fields=sum(actual["fields"].get(k)==v for k,v in fields.items())
        ok=actual["status"]==exp["status"] and (not exp["issue"] or exp["issue"] in actual["issues"]) and (not exp["kind"] or exp["kind"]==actual["type"]) and match_fields==len(fields)
        docs.append({"id":id,"format":exp["format"],"expected":exp["status"],"actual":actual["status"],"expected_issue":exp["issue"],"issues":actual["issues"],"fields_expected":len(fields),"fields_matched":match_fields,"outcome":"blocked" if blocked else "pass" if ok else "fail"})
    links=[]
    for row in r["links"]:
        k=row["order"]+":"+row["document"];s,i=lt[k]
        links.append({"id":k,"expected":s,"actual":row["status"],"outcome":"pass" if row["status"]==s and (i is None or i in row["issues"]) else "fail","issues":row["issues"]})
    return {"scope":"synthetic, labeled single-line fixtures; not real-world validation","ocr_environment":probe(),"elapsed_seconds":elapsed,"documents":docs,"links":links,
            "counts":{k:sum(x["outcome"]==k for x in docs+links) for k in ("pass","fail","blocked")},"production_authorized":False}
if __name__=="__main__":
    result=benchmark()
    with Path(sys.argv[1]).open("x",encoding="utf8") as f:json.dump(result,f,indent=2,ensure_ascii=False)
    print(result["counts"])
