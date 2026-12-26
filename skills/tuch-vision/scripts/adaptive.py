"""Bounded, opt-in, synthetic-calibrated OCR image preprocessing."""
from __future__ import annotations
import json
import hashlib
import tempfile
import subprocess
from pathlib import Path
import numpy as np
from PIL import Image, ImageOps, ImageFilter
from ocr_local import recognize

ACTIONS = ("original", "contrast", "scale2", "deskew", "deskew_contrast", "contrast_sharp", "contrast_scale2")
GROUPS = ("blank", "skew", "faint", "tiny", "soft", "normal")
POLICY = Path(__file__).resolve().parents[1] / "references" / "adaptive-policy.json"
MAX_PIXELS = 25_000_000


def gray(image):
    return ImageOps.grayscale(image)


def estimate_angle(image):
    """Maximize horizontal projection sharpness, without OCR or reference text."""
    im = gray(image)
    im.thumbnail((720, 480))
    arr = np.asarray(im, dtype=float)
    lo, hi = np.percentile(arr, [0.5, 95])
    if hi - lo < 5:
        return 0.0
    # Separate ink from background; dark text on light paper only.
    mask = Image.fromarray(np.uint8(arr < (lo + hi)/2)*255)
    def score(a):
        rot = mask.rotate(a, resample=Image.Resampling.NEAREST, expand=True, fillcolor=0)
        counts = np.asarray(rot, dtype=float).sum(axis=1)/255
        return float(np.dot(np.diff(counts), np.diff(counts))) / max(float(counts.sum()), 1)
    coarse = list(range(-22, 23, 2))
    best = max(coarse, key=lambda a: (score(a), -abs(a)))
    best = max((a for a in range(max(-22,best-2), min(22,best+2)+1)), key=lambda a: (score(a),-abs(a)))
    return float(best) if score(best) > 1.15*score(0) else 0.0


def features(image):
    im = gray(image)
    im.thumbnail((720, 480))
    arr = np.asarray(im, dtype=float)
    lo, hi = np.percentile(arr, [0.5, 95])
    contrast = float(hi-lo)
    angle = estimate_angle(im)
    # Thin text bands; computed from the projected ink mask after rough deskew.
    ink = np.asarray(im.rotate(angle, expand=True, fillcolor=255), dtype=float) < (lo+hi)/2
    rows = ink.sum(axis=1) > 1
    edges = np.diff(np.r_[False, rows, False].astype(int))
    spans = np.where(edges == -1)[0]-np.where(edges == 1)[0]
    band = float(np.median(spans)) if len(spans) else 0.0
    # Normalize edge variation by contrast; low values suggest blur.
    dx = np.abs(np.diff(arr, axis=1)); dy = np.abs(np.diff(arr, axis=0))
    sharp = float(max(np.percentile(dx, 98) if dx.size else 0,
                      np.percentile(dy, 98) if dy.size else 0)/max(contrast,1))
    group = ("blank" if contrast < 5 else "skew" if abs(angle) >= 4 else
             "faint" if contrast < 80 else "tiny" if 0 < band < 13 else
             "soft" if sharp < .12 else "normal")
    return {"group":group,"contrast":contrast,"angle":angle,"band":band,"sharpness":sharp}


def transform(image, action, feat=None):
    if action not in ACTIONS:
        raise ValueError("unknown treatment")
    if action == "original":
        return image.copy()
    if image.width*image.height > MAX_PIXELS:
        raise ValueError("input too large")
    im = gray(image)
    if "deskew" in action:
        angle = (feat or features(im))["angle"]
        im = im.rotate(angle, resample=Image.Resampling.BICUBIC, expand=True, fillcolor=255)
    if "contrast" in action:
        im = ImageOps.autocontrast(im, cutoff=0.1)
    if "sharp" in action:
        im = im.filter(ImageFilter.UnsharpMask(radius=1.5, percent=170, threshold=2))
    if "scale2" in action:
        if im.width*im.height*4 > MAX_PIXELS or max(im.size)*2 > 20000:
            raise ValueError("scale exceeds limits")
        im = im.resize((im.width*2, im.height*2),Image.Resampling.LANCZOS)
    if im.width*im.height > MAX_PIXELS:
        raise ValueError("transform exceeds pixel limit")
    return im


def load_policy(path=POLICY):
    obj=json.loads(Path(path).read_text(encoding="utf-8"))
    if obj.get("schema")!=1 or obj.get("language")!="eng" or set(obj.get("rules",{})) != set(GROUPS):
        raise ValueError("invalid frozen policy")
    if any(v not in ACTIONS for v in obj["rules"].values()):
        raise ValueError("invalid treatment in policy")
    if obj["rules"]["blank"]!="original":
        raise ValueError("blank images may not be transformed")
    return obj


def select_action(feat, policy):
    return policy["rules"].get(feat["group"], "original")


def run_action(path, language, action, feat=None):
    if action == "original":
        return recognize(path,language)
    with Image.open(path) as im:
        processed=transform(im,action,feat)
    with tempfile.TemporaryDirectory(prefix="tuch-adaptive-") as tmp:
        p=Path(tmp)/"candidate.png"
        processed.save(p)
        return recognize(p,language)


def adaptive_recognize(path, language, policy=None):
    # The learned policy is English-only; other languages safely use original.
    if language != "eng":
        return {"text":recognize(path,language),"group":"other_language",
                "action":"original","fallback":False}
    policy=policy or load_policy()
    with Image.open(path) as im:
        feat=features(im)
    action=select_action(feat,policy)
    fallback=False
    try:
        text=run_action(path,language,action,feat)
    except (ValueError,OSError,RuntimeError,subprocess.SubprocessError):
        if action=="original":
            raise
        text=""
    if not text and action!="original":
        text=recognize(path,language)
        fallback=True
    return {"text":text,"group":feat["group"],"action":action,
            "fallback":fallback}


def policy_digest(path=POLICY):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()
