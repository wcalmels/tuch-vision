"""Explicit normalizer for the native V0.16/17 semantic report. No external calls."""
import argparse,json,re
from pathlib import Path
from tiae import path_in,read_json,require,identifier,sha,hash_file,typed

def semantic_manifest(root,report_file,mapping):
    """Map report IDs to original authorized sources; report itself is pinned too.
    Never mark review documents as observed. Numeric claims only for known units.
    """
    report=read_json(root,report_file);require(report.get("schema")=="vision-semantic-result/1","semantic report schema")
    docs=report.get("documents");require(isinstance(docs,dict) and 1<=len(docs)<=29 and set(docs)==set(mapping),"mapping must cover exact report IDs")
    p=path_in(root,report_file);sources=[{"id":"extraction-report","file":str(p.relative_to(root)),"sha256":hash_file(p)}];claims=[]
    def add(id,key,value,kind,unit,state,loc):
        if state=="observed":typed(value,kind,unit)
        claims.append({"id":key,"key":key,"value":value if state=="observed" else None,"kind":kind,"unit":unit,"sources":["source:"+id,"extraction-report"],"locator":loc,"extractor":"tuch-semantic-v1","state":state})
    for id,doc in sorted(docs.items()):
        identifier(id);path_in(root,mapping[id],False)
        require(isinstance(doc,dict),"document object")
        pin=doc.get("source_sha256")
        # No source digest means no usable provenance. Refuse the whole adapter request.
        sha(pin);sources.append({"id":"source:"+id,"file":mapping[id],"sha256":pin})
        f=doc.get("fields",{});items=doc.get("items",{})
        require(isinstance(f,dict) and isinstance(items,dict) and len(items)<=100,"bounded report fields")
        state="observed" if doc.get("status")=="checks_passed" and not doc.get("issues") else "unresolved"
        for field in ("id","order_ref","counterparty","currency"):
            if field in f:add(id,id+"."+field,f[field],"text",None,state,"/documents/"+id+"/fields/"+field)
        cur=f.get("currency")
        if cur in ("CLP","USD","EUR"):
            for field in ("net","tax","total"):
                if field in f:add(id,id+"."+field,f[field],"decimal",cur,state,"/documents/"+id+"/fields/"+field)
        for sku,row in sorted(items.items()):
            identifier(sku);require(isinstance(row,dict),"row");u=row.get("unit")
            if u not in ("t","kg","m3","unit","trip","hour"):continue
            for field,unit in (("quantity",u),("unit_price",cur+"/"+u if cur in ("CLP","USD","EUR") else None),("net",cur if cur in ("CLP","USD","EUR") else None)):
                if field in row and unit is not None:
                    add(id,id+"."+sku+"."+field,row[field],"decimal",unit,state,"/documents/"+id+"/items/"+sku+"/"+field)
    require(len(claims)<=1000,"claim count")
    return {"schema":"tiae-evidence/1","sources":sources,"claims":claims}

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--project",required=True);p.add_argument("--report",required=True);p.add_argument("--mapping",required=True);p.add_argument("--out",required=True);a=p.parse_args(argv)
    try:
        root=Path(a.project).resolve(strict=True);out=path_in(root,a.out,False);require(not out.exists() and out.suffix==".json" and out.parent.is_dir(),"new JSON required")
        mapping=read_json(root,a.mapping);require(isinstance(mapping,dict),"mapping")
        r=semantic_manifest(root,a.report,mapping)
        with out.open("x",encoding="utf8") as f:json.dump(r,f,ensure_ascii=False,indent=2)
        print("Normalized claims; human review required");return 0
    except Exception as e:print(json.dumps({"status":"error","type":type(e).__name__}));return 2
if __name__=="__main__":raise SystemExit(main())
