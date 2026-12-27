"""Local, audit-only TUCH-Vision 0.17.0 adapter; Python 3.11+."""
from __future__ import annotations

import argparse
from ocr_local import probe as ocr_probe, audit_units, markdown as ocr_markdown
import contextlib
import json
import re
import sys
import tempfile
from pathlib import Path
from zipfile import ZipFile

VERSION = "0.17.0"
CORE_VERSION = "0.2.1"
MAX_FILE = 50 * 1024 * 1024
MAX_EXPANDED = 250 * 1024 * 1024
MAX_IMAGES = 200
MAX_PIXELS = 25_000_000


def doctor():
    result = {"skill_version": VERSION, "python": sys.version.split()[0],
              "core_version": None, "core_ready": False, "ocr_backends": [],
              "phics": "not_enabled", "spectral": "not_enabled", "native_ocr": ocr_probe()}
    try:
        import tuch_vision
        from tuch_vision.vision.ocr import available_backends
        result["core_version"] = tuch_vision.__version__
        result["core_ready"] = tuch_vision.__version__ == CORE_VERSION
        result["ocr_backends"] = available_backends()
    except Exception as exc:
        result["error"] = type(exc).__name__
    return result


def inside(root, value, *, exists=True):
    p = Path(value)
    p = p if p.is_absolute() else root / p
    resolved = p.resolve(strict=exists)
    if not resolved.is_relative_to(root):
        raise ValueError("path must stay inside authorized project")
    # Reject explicit symlinks in the path, including dangling output links.
    for part in (p, *p.parents):
        if part == root:
            break
        if part.is_symlink():
            raise ValueError("symlink paths are not accepted")
    return resolved


def file_limit(p):
    if not p.is_file() or p.stat().st_size > MAX_FILE:
        raise ValueError("expected a regular file of at most 50 MiB")


def image_limit(source):
    from PIL import Image
    with Image.open(source) as im:
        w, h = im.size
        if w * h > MAX_PIXELS or max(w, h) > 20000:
            raise ValueError("image exceeds pixel limit")


def check_docx(p, *, figures=False):
    file_limit(p)
    if p.suffix.lower() != ".docx":
        raise ValueError("expected DOCX")
    with ZipFile(p) as z:
        entries = z.infolist()
        if len(entries) > 10000 or sum(i.file_size for i in entries) > MAX_EXPANDED:
            raise ValueError("DOCX expanded size or entry count exceeds limit")
        if "word/document.xml" not in z.namelist():
            raise ValueError("not a Word document")
        media = [i for i in entries if i.filename.startswith("word/media/")]
        if len(media) > MAX_IMAGES:
            raise ValueError("too many embedded media files")
        if figures:
            names = set()
            for item in media:
                name = Path(item.filename).name
                if name in names or name in ("", ".", "..") or item.is_dir():
                    raise ValueError("ambiguous embedded media name")
                names.add(name)
                if item.file_size > MAX_FILE:
                    raise ValueError("embedded media too large")
                with z.open(item) as stream:
                    image_limit(stream)


def check_folder(p, extensions, *, case_sensitive=False):
    if not p.is_dir():
        raise ValueError("expected image folder")
    n = total = 0
    for child in p.iterdir():
        if child.is_symlink():
            raise ValueError("symlinks inside input folders are not accepted")
        suffix = child.suffix if case_sensitive else child.suffix.lower()
        if child.is_file() and suffix in extensions:
            file_limit(child)
            image_limit(child)
            total += child.stat().st_size
            n += 1
            if n > MAX_IMAGES or total > MAX_EXPANDED:
                raise ValueError("folder exceeds image count or byte limit")
    if n == 0:
        raise ValueError("no supported images found")


def health_report(root, *, with_signals=False):
    from tuch_vision.profile import load_profile
    from tuch_vision.signals import collect_chapters, book_aggregate
    profile = root / "manuscript.toml"
    if profile.exists() or profile.is_symlink():
        file_limit(inside(root, profile))
    prof = load_profile(root)
    outline = inside(root, prof.path("outline"))
    drafts = inside(root, prof.path("drafts"))
    approved = inside(root, prof.path("approved"))
    if not drafts.is_dir() or not approved.is_dir():
        raise ValueError("drafts and approved must be directories")
    file_limit(outline)
    data = json.loads(outline.read_text(encoding="utf-8"))
    from tuch_vision.signals import _iter_units
    ids = set()
    for u in _iter_units(data):
        cid = u.get("id")
        if not isinstance(cid, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", cid) or cid in ids:
            raise ValueError("chapter IDs must be unique safe identifiers")
        ids.add(cid)
        for folder in (drafts, approved):
            inside(root, folder / (cid + ".md"), exists=False)
    if not ids:
        raise ValueError("no editorial units in outline")
    chapters = collect_chapters(data, drafts, approved)
    aggregate = book_aggregate(chapters)
    lines = ["# Editorial progress", "",
             "Declared outline values and Markdown file presence. This section does not contain PhiCS or spectral scoring.", ""]
    for key, val in aggregate.items():
        lines.append(f"- {key}: {val:.3f}")
    lines += ["", "| Chapter ID | Declared words | Target | File present |", "|---|---:|---:|---|"]
    for ch in chapters:
        lines.append(f"| {ch.chapter_id} | {ch.words_current} | {ch.words_target} | {ch.has_file} |")
    result = ("\n".join(lines) + "\n", len(chapters))
    if with_signals:
        return (*result, [{"approved":ch.status=="approved" and (approved / (ch.chapter_id + ".md")).is_file(), "signals":ch.as_dict()} for ch in chapters])
    return result


def audit(args):
    root = Path(args.project).resolve(strict=True)
    if not root.is_dir():
        raise ValueError("project directory required")
    out = inside(root, args.out, exists=False)
    if out.suffix.lower() != ".md" or out.exists() or not out.parent.is_dir():
        raise ValueError("output must be a new Markdown file in an existing project folder")
    info = doctor()
    if not info["core_ready"]:
        raise RuntimeError("core 0.2.1 unavailable; run doctor")
    if args.ocr and (not info["native_ocr"]["available"] or args.ocr_lang not in info["native_ocr"]["languages"]):
        raise RuntimeError("OCR requested but native Tesseract or requested language unavailable")
    if (args.adaptive or args.multipath or args.observer) and not args.ocr:
        raise ValueError("adaptive/multipath requires --ocr")
    if getattr(args,"supervisor_shadow",False) and (not args.observer or any(getattr(args,k,False) for k in ("insight_shadow","selector_shadow","recovery_shadow"))):
        raise ValueError("--supervisor-shadow requires --observer and --ocr; choose one recovery mode")
    if getattr(args,"supervisor_budget",None) is not None and not getattr(args,"supervisor_shadow",False):
        raise ValueError("--supervisor-budget requires --supervisor-shadow")
    if getattr(args,"insight_shadow",False) and (not args.observer or getattr(args,"selector_shadow",False) or getattr(args,"recovery_shadow",False)):
        raise ValueError("--insight-shadow requires --observer and --ocr; choose one recovery mode")
    if getattr(args,"insight_budget",None) is not None and not getattr(args,"insight_shadow",False):
        raise ValueError("--insight-budget requires --insight-shadow")
    if getattr(args,"selector_shadow",False) and (not args.observer or getattr(args,"recovery_shadow",False)):
        raise ValueError("--selector-shadow requires --observer and --ocr; not with --recovery-shadow")
    if getattr(args,"recovery_shadow",False) and not args.observer:
        raise ValueError("--recovery-shadow requires --observer and --ocr")
    if getattr(args,"coverage_shadow",False) and not args.observer:
        raise ValueError("--coverage-shadow requires --observer and --ocr")
    if sum((args.adaptive,args.multipath,args.observer))>1:
        raise ValueError("select only one adaptive mode")
    ocr_counts = None
    treatment_counts = None
    recovery_summary = None
    policy_sha = None
    route_attempts = None
    observer_reviews = None
    chapters = None
    integration = None
    if args.mode == "health":
        if getattr(args,"engines",False):
            report, units, chapters = health_report(root, with_signals=True)
        else:
            report, units = health_report(root)
        status = "completed"  # not a certification
    else:
        source = inside(root, args.input)
        if args.mode == "toc":
            check_docx(source)
            from tuch_vision.toc import run_toc
            r = run_toc(source, action="audit", max_level=args.levels)
            units, report = r.heading_count, r.to_markdown()
            status = "review" if not r.ok else "completed"
        else:
            from tuch_vision.vision import VisionAgent

            class LocalVision(VisionAgent):
                def _score_spectral(self, channels=None):
                    return ["Spectral integration disabled by skill adapter."]

            with tempfile.TemporaryDirectory(prefix="tuch-vision-") as work:
                agent = LocalVision(do_ocr=False, use_phics=False, verbose=False,
                                    work_dir=Path(work))
                if args.mode == "figures" and source.is_file():
                    check_docx(source, figures=True)
                    r = agent.audit_docx(source)
                elif args.mode == "figures":
                    check_folder(source, {".png", ".jpg"}, case_sensitive=True)
                    r = agent.audit_folder(source)
                else:
                    check_folder(source, {".png", ".jpg", ".jpeg", ".webp", ".bmp"})
                    r = agent.audit_screens(source, recursive=False)
                units, report = len(r.units), r.to_markdown()
                status = "review" if not units or any(u.status != "ok" for u in r.units) else "completed"
                if args.ocr:
                    rows = audit_units(r.units, args.ocr_lang, adaptive=args.adaptive, multipath=args.multipath, observer=args.observer, coverage_shadow=getattr(args,"coverage_shadow",False), recovery_shadow=getattr(args,"recovery_shadow",False), selector_shadow=getattr(args,"selector_shadow",False), insight_shadow=getattr(args,"insight_shadow",False), insight_budget=getattr(args,"insight_budget",None), supervisor_shadow=getattr(args,"supervisor_shadow",False), supervisor_budget=getattr(args,"supervisor_budget",None))
                    if args.adaptive or args.multipath or args.observer:
                        if args.observer:
                            from observer import policy_digest
                            observer_reviews=sum(row.get("review",row["status"]!="recognized") for row in rows)
                            route_attempts=sum(len(row.get("attempts",[])) for row in rows)
                        elif args.multipath:
                            from multipath import policy_digest
                            route_attempts=sum(len(row.get("attempts",[])) for row in rows)
                        else:
                            from adaptive import policy_digest
                        policy_sha = policy_digest()
                        treatment_counts = {}
                        for row in rows:
                            action = "original (fallback)" if row.get("fallback") else row.get("action","none")
                            treatment_counts[action] = treatment_counts.get(action,0)+1
                    ocr_counts = {key: sum(row["status"] == key for row in rows)
                                  for key in ("recognized", "empty", "failed", "missing_media")}
                    if getattr(args,"recovery_shadow",False) or getattr(args,"selector_shadow",False) or getattr(args,"insight_shadow",False) or getattr(args,"supervisor_shadow",False):
                        recovered=[row["recovery_shadow"] for row in rows if "recovery_shadow" in row]
                        recovery_summary={"suggestions":sum(x["status"]=="suggested" for x in recovered), "extra_attempts":sum(x["extra_calls"] for x in recovered), "evaluated":len(recovered)}
                        if getattr(args,"selector_shadow",False):
                            recovery_summary.update({"selector":True,"cache_hits":sum(x.get("cache_hits",0) for x in recovered),"route_evaluations":sum(x.get("route_evaluations",0) for x in recovered),"pruned":sum(x["reason"]=="impossible_unique_insertion" for x in recovered)})
                        if getattr(args,"insight_shadow",False):
                            recovery_summary.update({"insight":True,"budget":getattr(args,"insight_budget",None) if getattr(args,"insight_budget",None) is not None else 6,"cache_hits":sum(x.get("cache_hits",0) for x in recovered),"budget_exhausted":sum(x["reason"]=="budget_exhausted" for x in recovered),"scout_pruned":sum(x["reason"] in ("impossible_sparse_insertion","impossible_unique_insertion") for x in recovered)})
                            if recovery_summary["budget_exhausted"]:status="review"
                        if getattr(args,"supervisor_shadow",False):
                            recovery_summary.update({"supervisor":True,"budget":getattr(args,"supervisor_budget",None) if getattr(args,"supervisor_budget",None) is not None else 6,"choices":{k:sum(x.get("choice")==k for x in recovered) for k in ("v10","v11","v12","skip")},"budget_exhausted":sum(x["reason"]=="budget_exhausted" for x in recovered),"cache_hits":sum(x.get("cache_hits",0) for x in recovered)})
                            if recovery_summary["budget_exhausted"]:status="review"
                        if recovery_summary["suggestions"] or any(x["status"]=="failed" for x in recovered):status="review"
                    report += ocr_markdown(rows, args.ocr_lang)
                    if not rows or any(row["status"] != "recognized" or row.get("review",False) for row in rows):
                        status = "review"
    if getattr(args,"engines",False):
        from engines import bundle, markdown
        integration = bundle(args.mode,status,units,report,chapters,ocr_counts)
        report += markdown(integration)
        if integration["review"]:
            status = "review"
    header = (f"<!-- TUCH-Vision Skill {VERSION}; core {CORE_VERSION}; mode {args.mode}; "
              f"OCR requested {args.ocr}; adaptive {args.adaptive}; multipath {args.multipath}; observer {args.observer}; external engines {bool(integration)}; spectral disabled -->\n\n")
    # Exclusive creation: no overwrite, even if another process creates the file first.
    with out.open("x", encoding="utf-8") as stream:
        stream.write(header + report)
    return {"status": status, "units": units, "report": str(out),
            "ocr_requested": args.ocr, "ocr_counts": ocr_counts, "adaptive": args.adaptive, "multipath":args.multipath, "observer":args.observer,"observer_reviews":observer_reviews, "route_attempts":route_attempts, "treatments": treatment_counts, "policy_sha256": policy_sha, "phics": integration["results"]["phics"]["status"] if integration else "not_executed", "spectral": "not_executed", "engines": integration, "recovery_shadow": recovery_summary}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="mode", required=True)
    sub.add_parser("doctor")
    for mode in ("figures", "screens", "toc", "health"):
        p = sub.add_parser(mode)
        p.add_argument("--project", required=True)
        p.add_argument("--out", required=True)
        p.add_argument("--engines", action="store_true", help="explicit opt-in to trusted local FlowCert, TADE and PhiCS imports")
        if mode != "health":
            p.add_argument("--input", required=True)
        if mode in ("figures", "screens"):
            p.add_argument("--ocr", action="store_true")
            p.add_argument("--ocr-lang", default="eng")
            p.add_argument("--adaptive", action="store_true")
            p.add_argument("--multipath",action="store_true")
            p.add_argument("--observer",action="store_true")
            p.add_argument("--supervisor-shadow",action="store_true",help="experimental evidence-conditioned strategy supervisor")
            p.add_argument("--supervisor-budget",type=int,choices=range(7),default=None,help="max extra OCR attempts per image (default 6)")
            p.add_argument("--insight-shadow",action="store_true",help="experimental staged risk-first recovery")
            p.add_argument("--insight-budget",type=int,choices=range(7),default=None,help="max extra OCR attempts per image (default 6)")
            p.add_argument("--selector-shadow",action="store_true",help="experimental efficient recovery with per-audit exact-raster cache")
            p.add_argument("--recovery-shadow",action="store_true",help="experimental recovery suggestions; preserve original and require review")
            p.add_argument("--coverage-shadow",action="store_true",help="experimental line-coverage diagnostic only; no policy changes")
        else:
            p.set_defaults(ocr=False, adaptive=False, multipath=False,observer=False)
        if mode == "toc":
            p.add_argument("--levels", type=int, choices=(1, 2, 3), default=2)
    args = parser.parse_args(argv)
    try:
        with contextlib.redirect_stdout(sys.stderr):
            result = doctor() if args.mode == "doctor" else audit(args)
        print(json.dumps(result, ensure_ascii=False))
        return 0 if args.mode != "doctor" or result["core_ready"] else 2
    except Exception as exc:
        print(json.dumps({"status": "error", "error": str(exc), "type": type(exc).__name__}))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
