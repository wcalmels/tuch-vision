# Commercial pilot / Piloto comercial — v0.14.0

**PRE-BETA / PILOT_BLOCKED.** Independent distribution is possible after
validation; neither marketplace acceptance nor production quality is established.
The baseline structural audit stays local-first, native OCR is opt-in, and
FlowCert/TADE/PhiCS remain optional separately installed engines. Historical
adaptive strategies are research-only, not automatically selected.

## Install / Instalación

1. Extract the ZIP into a trusted directory. Copy the complete skill directory
   into the agent's authorized skill location, following that agent's instructions.
2. Use Python 3.11+ with the pinned tuch-vision core 0.2.1. Run
   `python scripts/bootstrap.py --venv /path/to/new-venv` for an installation
   plan only. `--apply` explicitly authorizes a new venv and network installation
   of the pinned core; review the source and accept before running it. It never
   installs OS packages or language models.
3. With the chosen interpreter, run `python scripts/audit.py doctor` and
   `python scripts/pilot.py doctor`. Install trusted local Tesseract and
   language data separately. English (eng) and Spanish (spa) are checked
   independently. Missing models block testing; there is no language fallback.

Agent-specific installation and marketplace checkout are not validated here.

## Pilot / Piloto

Prepare an authorized directory containing raster images and independent UTF-8
ground-truth text. For PDFs, render pages or regions locally first; do not use
OCR itself as truth. Separate synthetic from real samples. Review authorization,
redact where appropriate and use opaque IDs. Copy the example manifest.
For each real language use at least 20 distinct representative cases, including
challenging scans; cross-check transcriptions independently. Exact duplicate
image bytes are rejected, but near-duplicates and source authorization must be
reviewed by the operator. No cloud services or automatic upload.

    python scripts/pilot.py run --project /path/to/pilot --manifest manifest.json --out pilot-results.json

Salida / Output: metrics, case IDs, preflight and decision; no source content.
The fixed gate requires both models, >=20 executed real cases per language,
mean normalized CER <=5%, max CER <=20%, exact match >=80%, and no blocked
or failed submitted cases. CER/WER use the existing normalized OCR comparator.
This is an engineering pilot gate, not a statistical guarantee, certification,
or permission to deploy.

## Distribution / Distribución

Proposed positioning: "Local document and visual audit for AI agents, with
opt-in OCR and auditable evidence." / "Auditoría visual y documental local
para agentes de IA, con OCR opcional y evidencia trazable."

Offer a free structural-audit sample and a paid convenience/support tier only
after the pilot gate and independent install/agent checks. Do not promise
Spanish accuracy, medical/clinical validity, external API availability, automatic
certification, or marketplace sales. Verify redistribution rights and marketplace
terms before listing. Keep the proprietary engine source and keys outside the ZIP.
