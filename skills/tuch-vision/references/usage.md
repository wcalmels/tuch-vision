# Usage / Uso

Prerequisite: Python 3.11+, the existing MIT core at commit
`441988db084e640a29461a59ee859d57946e1733` (version 0.2.1).
Install in an isolated virtual environment only with approval:

    python -m venv .venv
    # Activate .venv using your platform's normal procedure.
    python -m pip install "git+https://github.com/wcalmels/tuch-vision.git@441988db084e640a29461a59ee859d57946e1733"

Optional OCR: install the core's OCR extra, or a local supported backend, only with user approval.
Backend detection is not an OCR execution test. See core documentation for dependencies.
No account or external API key is required by this adapter.

From the skill directory (or use the script's absolute path):

    python scripts/audit.py doctor
    python scripts/audit.py figures --project /path/book --input manuscript.docx --out figures-report.md
    python scripts/audit.py figures --project /path/book --input figures --out figures-report.md --ocr
    python scripts/audit.py screens --project /path/book --input screenshots --out screens-report.md
    python scripts/audit.py toc --project /path/book --input manuscript.docx --out toc-report.md
    python scripts/audit.py health --project /path/book --out health-report.md

Relative paths resolve inside --project. Existing reports are never overwritten.
Figure folder input: lowercase .png and .jpg; screenshots: PNG/JPG/JPEG/WEBP/BMP.
Folder scans are nonrecursive. DOCX figures must use supported raster media; unsupported
media may cause a refusal. Reports contain untrusted input-derived text.
Report status: completed (operation completed, not certified), review (findings or
no units), error (operation failed). Shell exit 2 signals errors/unavailable core.
OCR is opt-in; a detected backend may still fail per image. Check report warnings.
No network sandbox is implemented: execute on trusted inputs, in an isolated environment,
with network disabled if strict offline operation is required.

## Español

Instala el motor en un entorno virtual con autorización. Ejecuta doctor antes de
auditar. Indica el directorio del proyecto, el archivo o carpeta autorizados y un
informe nuevo. No se modifica el original. OCR requiere autorización y backend
local disponible. El informe de salud usa los valores declarados en el esquema
del manuscrito; no cuenta palabras ni calcula PhiCS. Revisa los hallazgos y las
limitaciones antes de publicar. No interpretes los resultados como certificación.
