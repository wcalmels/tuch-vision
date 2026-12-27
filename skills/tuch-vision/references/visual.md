# V0.17 visual reconstruction (pre-beta)
Opt-in local visual.py accepts single-frame raster images, max 8 per manifest.
Grid mode: provide tight axis-aligned rectangular ROI [x0,y0,x1,y1] in original
pixels, or null if entire image is the tight grid. Dark ruled lines must span
the ROI and be substantially continuous; no arbitrary borderless, merged-cell,
rotated or perspective tables. Maximum 40 cells per image. Outputs row/column
indices and original-image interior bounding boxes. Geometry alone does not
establish text correctness. Optional --ocr invokes single-line native OCR
per cell; empty or unreadable is not inferred. No automatic downstream ledger.
Regional_shadow: whole image only, --ocr required; English only. Horizontal
ink bands and two fixed PSM 7 routes (original crop and contrast/upscale);
max 16 bands, max 33 calls including baseline. Candidate requires exact typed
agreement and preservation of baseline fields. Same OCR engine, not independent
witnesses. No promotion, no automatic substitution, human review mandatory.
Language model unavailable blocks OCR, not geometric analysis. PDF may be rendered
separately by authorized operator; no PDF ingestion in this module.
    python scripts/visual.py --project /approved/project --manifest manifest.json --out result.json
Optional --engines invokes approved local FlowCert digest and TADE metadata;
PhiCS remains uncalibrated. SHA-256 and geometry don't prove authenticity.
Reports include OCR strings and fields; keep local, treat as untrusted data.
