"""Synthetic cross-source evidence and native semantic adapter integration."""
import copy,json,tempfile,sys
from pathlib import Path
from tiae import run,verify,hash_file,digest
from tiae_adapters import semantic_manifest
from benchmark_semantic import table,O,D,I
from semantic import run as semantic_run

def source(root,name,content="synthetic source"):
    p=root/(name+".txt");p.write_text(content);return {"id":name,"file":p.name,"sha256":hash_file(p)}
def claim(id,key,value,unit="t",sources=None,state="observed",kind="decimal"):
    return {"id":id,"key":key,"value":value,"kind":kind,"unit":unit,"sources":sources or ["po"],"locator":"line 1 declared","extractor":"synthetic-fixture","state":state}
def rule(id,op,*ks):
    return {"id":id,"op":op,"keys":list(ks),"severity":"critical"}
def base(root):
    s=[source(root,"po","order: 28 t, 3000 CLP/t"),source(root,"dispatch","dispatch: 14 t"),source(root,"invoice","invoice: 14 t")]
    c=[claim("qty","po.qty","28"),claim("price","po.price","3000","CLP/t"),claim("net","po.net","84000","CLP"),
       claim("sent","d.qty","14",sources=["dispatch"]),claim("bill","i.qty","14",sources=["invoice"]),claim("remain","po.remaining","14")]
    return {"schema":"tiae-evidence/1","sources":s,"claims":c}
def pack(*rules):return {"schema":"tiae-rules/1","pack_id":"logistics-fixture","rules":list(rules)}
def bench(engines=False):
    cases=[]
    def rec(name,expected,result):
        cases.append({"id":name,"expected":expected,"actual":result,"outcome":"pass" if expected==result else "fail"})
    with tempfile.TemporaryDirectory() as d:
        root=Path(d);m=base(root)
        rules=pack(rule("amount","mul_eq","po.qty","po.price","po.net"),rule("dispatch","lte","d.qty","po.qty"),rule("invoice","lte","i.qty","d.qty"),rule("balance","sum_eq","d.qty","po.remaining","po.qty"))
        r=run(root,m,rules)
        for v in r["body"]["findings"]:rec(v["id"],"PASS",v["status"])
        rec("repeatable_receipt",True,r["receipt_sha256"]==run(root,m,rules)["receipt_sha256"])
        rec("verify_anchor",True,verify(r,r["receipt_sha256"])["matches_external_anchor"])
        tampered=copy.deepcopy(r);tampered["body"]["findings"][0]["status"]="FAIL";rec("tampered_receipt",False,verify(tampered)["digest_valid"])
        tampered["receipt_sha256"]=digest(tampered["body"]);rec("rehashed_wrong_anchor",False,verify(tampered,r["receipt_sha256"])["matches_external_anchor"])
        def check(name,expected,modify,rule_=None):
            mm=copy.deepcopy(m);modify(mm)
            rr=run(root,mm,pack(rule_ or rule("test","mul_eq","po.qty","po.price","po.net")))
            rec(name,expected,rr["body"]["findings"][0]["status"])
        check("wrong_amount","FAIL",lambda mm:mm["claims"][2].update(value="84001"))
        check("wrong_units","ABSTAIN",lambda mm:mm["claims"][1].update(unit="CLP/kg"))
        check("wrong_currency","ABSTAIN",lambda mm:mm["claims"][2].update(unit="USD"))
        check("missing_claim","ABSTAIN",lambda mm:mm["claims"].pop(2))
        check("unresolved_claim","ABSTAIN",lambda mm:mm["claims"][2].update(value=None,state="unresolved"))
        check("conflict","ABSTAIN",lambda mm:mm["claims"].append(claim("conflict","po.qty","29")))
        check("normalized_agreement","PASS",lambda mm:mm["claims"].append(claim("agree","po.qty","28.000")))
        check("tampered_source","ABSTAIN",lambda mm:mm["sources"][0].update(sha256="0"*64))
        check("missing_source","ABSTAIN",lambda mm:mm["sources"][0].update(file="missing.txt"))
        check("overbilling","FAIL",lambda mm:mm["claims"][4].update(value="21"),rule("over","lte","i.qty","d.qty"))
        check("wrong_balance","FAIL",lambda mm:mm["claims"][5].update(value="15"),rule("sum","sum_eq","d.qty","po.remaining","po.qty"))
        check("independent_rule_unaffected","PASS",lambda mm:mm["sources"][0].update(sha256="0"*64),rule("independent","eq","d.qty","i.qty"))
        check("same_digest_different_claim","ABSTAIN",lambda mm:mm["claims"].append(claim("other","po.qty","30",sources=["po"])))
        # Actual native adapter: run V0.16 semantic pipeline and map report to original files.
        for n,kind,rows in [("o","order",O),("d","dispatch",D),("i","invoice",I)]:
            (root/(n+".txt")).write_text(table(kind,"PO-1" if n=="o" else n,rows))
        semantic_m={"schema":"vision-semantic/1","documents":[{"id":n,"file":n+".txt","language":"eng"} for n in ("o","d","i")],"groups":[{"order":"o","children":["d","i"],"closure":"open"}]}
        (root/"semantic-manifest.json").write_text(json.dumps(semantic_m))
        sem=semantic_run(root,"semantic-manifest.json")
        (root/"semantic-report.json").write_text(json.dumps(sem))
        em=semantic_manifest(root,"semantic-report.json",{n:n+".txt" for n in ("o","d","i")})
        p=pack(rule("native-mul","mul_eq","o.SALT.quantity","o.SALT.unit_price","o.SALT.net"),rule("native-eq","eq","i.SALT.quantity","d.SALT.quantity"))
        ar=run(root,em,p)
        for v in ar["body"]["findings"]:rec(v["id"],"PASS",v["status"])
        rec("adapter_graph_sources",True,all(len(v["sources"])==2 for v in ar["body"]["claims"].values()))
        (root/"o.txt").write_text("changed")
        rec("adapter_original_mutated","ABSTAIN",run(root,em,p)["body"]["findings"][0]["status"])
        bad=copy.deepcopy(m);bad["claims"][2]["value"]="80000"
        e=run(root,bad,pack(rule("bad","mul_eq","po.qty","po.price","po.net")),engines=engines)
        evidence={"graph_nodes":len(r["body"]["graph"]["nodes"]),"graph_edges":len(r["body"]["graph"]["edges"]),"receipt_sha256":r["receipt_sha256"],"sample_counts":r["body"]["counts"]}
    return {"scope":"synthetic claims and native semantic adapter; no real business documents","cases":cases,"counts":{k:sum(x["outcome"]==k for x in cases) for k in ("pass","fail")},"sample":evidence,"engines":e["body"].get("engines"),"production_authorized":False}
if __name__=="__main__":
    r=bench("--engines" in sys.argv);Path(sys.argv[1]).write_text(json.dumps(r,indent=2,ensure_ascii=False));print(r["counts"]);print(r["engines"])
