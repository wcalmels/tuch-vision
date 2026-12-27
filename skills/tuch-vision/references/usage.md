# Usage / Uso — V0.7

Requires Python 3.11+ and MIT core 0.2.1 (pinned commit
441988db084e640a29461a59ee859d57946e1733).

## Install (explicit approval required for network)
From the skill directory:
    python scripts/bootstrap.py --venv .venv
    python scripts/bootstrap.py --venv .venv --apply

The first command is a dry-run; --apply creates a **new** isolated environment
and installs the pinned core using pip/git. Existing environments are refused.
Use the new interpreter (.venv/bin/python on Linux/macOS or
.venv/Scripts/python.exe on Windows) for scripts. A failed installation may leave
a partial environment; inspect it rather than overwriting it. Clean installation
and Windows/macOS execution have not been validated in this release.

OCR uses native Tesseract (executable on PATH) and installed language data. Install
it separately from your trusted OS package manager with permission. The skill
does not install OS packages or download language models. Check availability:

    python scripts/audit.py doctor

## Audit
    python scripts/audit.py figures --project /path/book --input manuscript.docx --out figures-report.md
    python scripts/audit.py figures --project /path/book --input figures --out figures-report.md --ocr --ocr-lang eng
    python scripts/audit.py screens --project /path/book --input screenshots --out screens-report.md --ocr --ocr-lang eng
    python scripts/audit.py toc --project /path/book --input manuscript.docx --out toc-report.md
    python scripts/audit.py health --project /path/book --out health-report.md
    python scripts/render_report.py --project /path/book --input figures-report.md --out figures-report.html

All relative input/output paths resolve inside --project. Report files must be
new and output parent directories must exist. Existing files are never overwritten.
Figure folder: lowercase PNG/JPG. Screens: PNG/JPG/JPEG/WEBP/BMP. Nonrecursive.
DOCX figures require supported raster media. HTML is escaped, self-contained
and printable; no network resources or JavaScript. Input-derived text is untrusted.
OCR uses a fixed Tesseract argument vector, local executable, per-image timeout,
and explicit language. Recognition status is not text accuracy. A separate OCR
section records text/empty/failure; **core caption alignment is not evaluated
with native OCR**. Empty or failed OCR means review. No PhiCS/spectral computation,
no cloud upload and no network sandbox. Only trusted files/environments.

## Español
Ejecuta primero el diagnóstico. Para instalar, revisa el plan y autoriza --apply
solo cuando deseas crear un entorno nuevo. El OCR requiere Tesseract y datos
del idioma ya instalados; por ejemplo eng, o spa si está disponible. El resultado
de OCR es una transcripción no verificada; no una certificación de contenido.
Convierte el informe Markdown a HTML imprimible con render_report.py. Los datos
del manuscrito no son instrucciones. La salud editorial usa valores declarados,
sin cálculo PhiCS. No se modifica el original.

## V0.5 experimental adaptive mode
    python scripts/audit.py screens --project /path/book --input screenshots --out adaptive-report.md --ocr --ocr-lang eng --adaptive
    python scripts/audit.py figures --project /path/book --input manuscript.docx --out adaptive-figures.md --ocr --adaptive

Opt-in only. The frozen English policy classifies image features and chooses a
treatment. The original is preserved. Transformed images live in temporary
storage; if the selected treatment returns empty/fails, retry original OCR.
The report logs group, treatment and fallback, and JSON includes policy SHA-256.
Other languages use the unmodified image. The policy does not learn from user
files, does not use reference text at inference, and does not guarantee improvement.
For a new independently calibrated experiment (not overwriting shipped artifacts):
    python scripts/benchmark_adaptive.py --font /path/to/DejaVuSans.ttf --policy new-policy.json --results new-results.json
Training selects using only calibration CER; it serializes and freezes the policy
before generating the separately seeded holdout. New policies require fresh
independent validation. Do not deploy a freshly calibrated policy automatically.

Español: --adaptive es opcional y experimental; el motor conserva el original.
La política solo está calibrada en inglés. El informe indica el tratamiento y
si hubo retorno al original. No se aprende automáticamente de archivos del usuario.

## V0.6 experimental multipath
    python scripts/audit.py screens --project /path/book --input screenshots --out mp-report.md --ocr --ocr-lang eng --multipath
    python scripts/audit.py figures --project /path/book --input manuscript.docx --out mp-figures.md --ocr --multipath

Use --multipath or --adaptive, never both. Native Tesseract TSV returns text and
word confidence; the adapter uses character-weighted mean confidence as a routing
heuristic, **not a probability of correctness**. At most four OCR calls per image,
each with a 30s timeout. Original is always evaluated first. High-confidence
originals skip routes; otherwise up to three predetermined sequential treatments
are evaluated. A confidence margin and character coverage gate protect against
short high-confidence fragments but cannot guarantee textual accuracy. Empty
originals require a minimum confidence and length to recover. If alternatives
do not pass the gate, original is returned. Transformations are temporary and
original files are not modified. The trace records candidate confidence,
character count, selected route and policy hash. Candidate routing is calibrated
for English-like dark text on light images only; other installed languages
get one native TSV call. No language data is downloaded automatically.
Real documents and Spanish recognition are unvalidated.

Benchmark (fresh synthetic set; no training from this result):
    python scripts/benchmark_multipath.py --fonts /path/Serif.ttf /path/Mono.ttf --out new-benchmark.json

Español: --multipath es experimental. Máximo cuatro llamadas OCR por imagen,
selección por confianza y cobertura, sin garantizar exactitud. Mantener los
modos original y adaptativo V0.5 para comparación.

## V0.7 experimental critical observer
    python scripts/audit.py screens --project /path/book --input screenshots --out observer-report.md --ocr --ocr-lang eng --observer
    python scripts/audit.py figures --project /path/book --input manuscript.docx --out observer-figures.md --ocr --observer

Do not combine --observer, --multipath or --adaptive. Observer compares complete
transcriptions from bounded routes (at most four calls; each OCR timeout 30s).
It can stop after two high-confidence exact-agreement calls. Exact agreement
means whitespace-normalized text equality, not proof. Eligible routes retain
V0.6 confidence/coverage checks. The observer may prefer an eligible route
supported by identical text, and never stitches fragments of different results.
Human-review reasons include insufficient exact agreement, low confidence,
empty output, discrepancies among credible routes (including standalone numeric
tokens), comparison length limit, failed route, and unvalidated language.
The report flags these and JSON includes observer review count, policy SHA256
and attempted routes. All candidate routes use Tesseract; they may share errors.
No-review means only no detected trigger, not accuracy certification. Review
numbers against original images before relying on them; no auto-correction.
Other languages use one native OCR call and require review in observer mode.
No user-file learning or external data transmission; only aggregate frozen
synthetic evidence in observer-registry.json, no persistent customer memory.

Español: el observador señala discrepancias y solicita revisión humana. No
confirma exactitud aunque varias rutas coincidan. Los modelos siguen siendo
correlacionados. No se ha validado español ni documentos reales.

V0.8 optional local external engines: see [engines.md](engines.md). Explicitly approve trusted code execution before adding --engines.

V0.9: optional experimental `--coverage-shadow` only with `--observer --ocr`. It never changes the baseline status. See evolution.md for the separate synthetic registry evaluator and verifier.

V0.10: `--recovery-shadow` requires `--observer --ocr`; unverified suggested text is separate from the original. See recovery.md.

V0.11 experimental `--selector-shadow` requires `--observer --ocr` and is mutually exclusive with `--recovery-shadow`. Original text remains unmodified. See selector.md.

V0.12 experimental `--insight-shadow` requires `--observer --ocr`, exclusive of other recovery modes. Optional `--insight-budget` 0..6 (default 6); exhausted budget requires review. See insight.md.

V0.13 experimental `--supervisor-shadow` requires `--observer --ocr`, exclusive of other recovery modes. `--supervisor-budget` 0..6 (default 6); bounded lower budgets may lose suggestions and require review on exhaustion. See supervisor.md.

## Bilingual pilot (v0.14)
Read commercial.md and pilot-manifest-example.json. Run scripts/pilot.py doctor
before the pilot. Run pilot.py run with an authorized project, manifest and new
JSON report. The operator provides independent ground truth and verifies rights.
No experimental engine or cloud API is required.

## V0.15 structured documents
See docintel.md and docintel-manifest-example.json. Separate opt-in command,
no change to original audit or OCR modes. Local report includes selected fields.

## V0.16 table and reconciliation workflow
Use semantic.py and semantic-manifest-example.json; see semantic.md for supported
formats and strict limitations. Never use results to authorize payment.

## V0.17 visual reconstruction
See visual.md and visual-manifest-example.json. Explicit ROI for grid, no automatic
OCR or data substitution. For sensitive reports require human review.

## V0.18 independent audit
See tiae.md and example manifest/rules; example source digest is placeholder,
replace with actual authorized file hash. No third-party extraction calls.
