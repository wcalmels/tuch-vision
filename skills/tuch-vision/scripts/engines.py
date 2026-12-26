"""Optional local external engine adapters. Explicit opt-in; no downloads or promotion."""
from __future__ import annotations
import hashlib
import importlib
import json
import math
from pathlib import Path
from statistics import median

CHANNELS = ("fill_ratio", "approval", "expansion_ok", "promises_ok", "file_ready")
MAX_CHAPTERS = 200

def digest(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode()).hexdigest()

def provenance(module):
    return hashlib.sha256(Path(module.__file__).read_bytes()).hexdigest()

def unavailable(exc):
    return {"status":"unavailable" if isinstance(exc, ImportError) else "failed", "error_type":type(exc).__name__}

def flowcert(evidence):
    """Use real FlowCert hash primitive; do not fabricate scientific receipt fields."""
    try:
        m = importlib.import_module("flowcert.receipts")
        actual = m.sha256(evidence)
        expected = digest(evidence)
        if actual != expected:
            raise ValueError("digest mismatch")
        return {"status":"executed", "scope":"canonical_digest_crosscheck", "digest":actual,
                "module_sha256":provenance(m), "scientific_certification":False}
    except Exception as exc:
        return unavailable(exc)

def tade(review, mode):
    """Use actual TADE RC2 metadata gate; no generated code or policy mutation."""
    if not review:
        return {"status":"not_applicable", "reason":"no_review_candidate"}
    try:
        m = importlib.import_module("discovery")
        record = {"id":"vision-review-"+mode, "dependencies":[],
                  "domain":"Local document audit; human-reviewed candidate only",
                  "tests":["independent_ground_truth", "held_out_regression"],
                  "status":"CANDIDATE", "production_authorized":False}
        if m.candidate_contract(record, set()) is not True:
            raise ValueError("candidate rejected")
        return {"status":"executed", "scope":"candidate_metadata_gate", "candidate":record,
                "module_sha256":provenance(m), "automatic_learning":False}
    except Exception as exc:
        return unavailable(exc)

def unit_float(value):
    if isinstance(value, bool) or not isinstance(value,(int,float)) or not math.isfinite(value) or not 0 <= value <= 1:
        raise ValueError("expected finite normalized signal")
    return float(value)

def phics(chapters):
    if chapters is None:
        return {"status":"not_applicable", "reason":"no_editorial_baseline"}
    if len(chapters)>MAX_CHAPTERS:
        return {"status":"not_applicable", "reason":"chapter_budget_exceeded"}
    approved=[c for c in chapters if c["approved"] and c["signals"]["file_ready"]==1]
    if len(approved)<3:
        return {"status":"not_applicable", "reason":"minimum_three_approved_files"}
    try:
        m=importlib.import_module("phics.phics")
        import numpy as np
        baselines={k:median(unit_float(c["signals"][k]) for c in approved) for k in CHANNELS}
        rows=[]
        for c in chapters:
            scores=[]
            for channel in CHANNELS:
                # Fresh model per observation prevents cross-channel or cross-chapter contamination.
                # The detector also uses NumPy legacy RNG; restore caller state.
                state=np.random.get_state()
                try:
                    np.random.seed(42)
                    model=m.PhiCS(lattice_size=10,encoding_dim=128,evolve_steps=2,seed=42,verbose=False)
                    model.learn("baseline",[baselines[channel]],"generic")
                    result=model.process([unit_float(c["signals"][channel])],"generic",noise_level=0)
                finally:
                    np.random.set_state(state)
                if result.recalled_label!="baseline":
                    raise ValueError("missing baseline recall")
                fid=unit_float(result.recall_fidelity)
                anomaly=unit_float(result.anomaly_score)
                scores.append({"channel":channel,"fidelity":fid,"anomaly":anomaly,
                               "review":fid<0.998 or anomaly>0.5})
            rows.append({"index":len(rows)+1,"scores":scores,"review":any(s["review"] for s in scores)})
        return {"status":"executed","scope":"experimental_editorial_signals",
                "baseline_count":len(approved),"baselines":baselines,"rows":rows,
                "review_count":sum(r["review"] for r in rows),"module_sha256":provenance(m),
                "calibrated":False}
    except Exception as exc:
        return unavailable(exc)

def bundle(mode, status, units, report, chapters=None, ocr_counts=None):
    # Only aggregate counts and a one-way digest go to FlowCert; no text or paths.
    p=phics(chapters)
    review=status=="review" or p.get("review_count",0)>0 or (mode=="health" and p["status"]!="executed")
    t=tade(review,mode)
    evidence={"schema":"vision-evidence/1","mode":mode,"status":status,"units":units,
              "ocr_counts":ocr_counts,"report_sha256":hashlib.sha256(report.encode()).hexdigest(),
              "phics":p,"tade":t}
    f=flowcert(evidence)
    results={"phics":p,"tade":t,"flowcert":f}
    return {"results":results,"review":review or any(r["status"] in ("unavailable","failed") for r in results.values())
            or (mode=="health" and p["status"]!="executed"),"evidence":evidence}

def markdown(integration):
    lines=["","## Optional TUCH engines","",
           "External engines are opt-in; output is not scientific certification or production authorization.","",
           "| Engine | Execution | Scope |","|---|---|---|"]
    for name,r in integration["results"].items():
        lines.append(f"| {name} | {r['status']} | {r.get('scope',r.get('reason',r.get('error_type','')))} |")
    p=integration["results"]["phics"]
    if p["status"]=="executed":
        lines += ["",f"Approved baseline units: {p['baseline_count']}. Experimental, uncalibrated fidelity; indices follow editorial table.","",
                  "| Unit index | Channel | Fidelity | Anomaly | Review |","|---:|---|---:|---:|---|"]
        for row in p["rows"]:
            for s in row["scores"]:
                lines.append(f"| {row['index']} | {s['channel']} | {s['fidelity']:.5f} | {s['anomaly']:.5f} | {s['review']} |")
    f=integration["results"]["flowcert"]
    if f["status"]=="executed":
        lines += ["",f"Evidence digest: `{f['digest']}`. Integrity crosscheck only, not authenticity or accuracy."]
    if integration["results"]["tade"]["status"]=="executed":
        lines += ["","TADE accepted candidate metadata only; independent ground truth and held-out regression required. No policy changes."]
    return "\n".join(lines)+"\n"
