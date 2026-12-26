"""Evidence-conditioned selector of fixed recovery strategies; no automatic promotion."""
from __future__ import annotations
import json
from pathlib import Path
from collections import defaultdict
from engines import digest
from recovery import recover,CANDIDATE_ID as PARENT
from selector import select,RouteCache
from insight import insight,CANDIDATE_ID as TRAINING
from strategy import coverage
CANDIDATE_ID="vision-contextual-supervisor-v1"
MODES=("v10","v11","v12")
MIN_SUPPORT=4
MIN_HISTORICAL_SAVING=.10

def context(text,calls):
    lines=sum(bool(x.strip()) for x in text.splitlines())
    if type(calls) is not int or not 1<=calls<=4 or lines not in (1,2):return "unknown"
    return f"{lines}:{calls}"

def compile_policy(record):
    """Fit only cost ranking on previously recorded, applicable paired synthetic cases."""
    e=record["result"]["evidence"]
    if e["candidate"]!=TRAINING or record["result"]["decision"]!="REJECTED_BY_GATE":raise ValueError("wrong training record")
    groups=defaultdict(list)
    for rows in e["splits"].values():
        for row in rows:
            if row["v10"]["status"]=="not_applicable":continue
            groups[context(row["baseline"],row["baseline_calls"])].append(row)
    rules={}
    for key,rows in sorted(groups.items()):
        totals={m:sum(x[m]["extra_calls"] for x in rows) for m in MODES}
        differences={m:sum(x[m]["suggested_text"]!=x["v10"]["suggested_text"] for x in rows) for m in MODES}
        alternatives=[m for m in MODES[1:] if len(rows)>=MIN_SUPPORT and differences[m]==0 and totals["v10"]>0 and 1-totals[m]/totals["v10"]>=MIN_HISTORICAL_SAVING]
        chosen=min(alternatives,key=lambda m:(totals[m],m)) if alternatives else "v10"
        rules[key]={"n":len(rows),"attempts":totals,"differences":differences,"selected":chosen}
    return {"schema":"vision-supervisor-policy/1","training_record_sha256":record["record_sha256"],
            "min_support":MIN_SUPPORT,"min_historical_saving":MIN_HISTORICAL_SAVING,
            "rules":rules,"fallback":"v10","production_authorized":False}

def load_policy():
    from evolve import verify_registry
    p=Path(__file__).resolve().parents[1]/"references/insight-registry.json"
    reg=json.loads(p.read_text());verify_registry(reg)
    return compile_policy(reg["records"][-1])

def choice(policy,ctx,budget):
    if type(budget) is not int or not 0<=budget<=6:raise ValueError("budget 0..6")
    if budget<6:return "v12","explicit_limited_budget"
    mode=policy["rules"].get(ctx,{}).get("selected","v10")
    if mode not in MODES:raise ValueError("invalid mode")
    return mode,"historical_context" if mode!="v10" else "conservative_fallback"

def supervise(path,language,baseline,policy,cache=None,budget=6):
    if cache is None:cache=RouteCache()
    ctx=context(baseline["text"],len(baseline.get("attempts",[])))
    mode,why=choice(policy,ctx,budget)
    # All recovery routes have the same applicability gate. Avoid OCR on non-applicable images.
    if language!="eng":
        child={"status":"not_applicable","reason":"language_not_validated","extra_calls":0,"suggested_text":None,"trace":[],"production_authorized":False}
        mode="skip";why="language_not_validated"
    else:
        c=coverage(path,baseline["text"])
        if c["status"]!="evaluated" or c["ink_bands"]!=c["ocr_lines"]+1 or c["ocr_lines"]<1:
            mode="skip";why="no_single_missing_line"
            child={"status":"not_applicable","reason":why,"extra_calls":0,"suggested_text":None,"trace":[],"production_authorized":False}
        elif mode=="v10":child=recover(path,language,baseline)
        elif mode=="v11":child=select(path,language,baseline,cache)
        else:child=insight(path,language,baseline,cache,budget)
    return {"candidate":CANDIDATE_ID,"choice":mode,"selection_reason":why,"context":ctx,"budget":budget,
            "policy_sha256":digest(policy),"status":child["status"],"reason":child["reason"],"extra_calls":child["extra_calls"],
            "suggested_text":child["suggested_text"],"cache_hits":child.get("cache_hits",0),"route_evaluations":child.get("route_evaluations",child["extra_calls"]),
            "child":child,"production_authorized":False}
