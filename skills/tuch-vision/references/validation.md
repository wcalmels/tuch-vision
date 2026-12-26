# FlowCert-style validation — 0.4.0

Core 0.2.1, commit 441988db084e640a29461a59ee859d57946e1733.
Linux, Python 3.12.16, Tesseract 5.5.0, English language.
23/23 adapter tests passed (15 inherited including updated language-negative
test + 8 new), including native OCR in a complete screenshot-to-HTML workflow.
5 original core test functions passed during V0.3; re-run in V0.4 direct harness.

Ten fixed synthetic cases, DejaVuSans font, Tesseract PSM 6: 7/10 exactly matched
after whitespace normalization, mean CER 15.0856%, WER 22.5%. Three hard cases
expose rotation, blur, faint text limits. Detailed data: ocr-benchmark.json.
No model tuning; no comparison with independent OCR products, no clinical,
scientific or real-world recognition accuracy claims. Spanish untested.
Dry-run install and existing-env refusal tested; clean network installation,
Windows/macOS and target-agent loading unverified. Actual PhiCS and spectral
not executed. FlowCert method only, not execution of the FlowCert engine.

Classification: CONDITIONAL — local engineering candidate.
