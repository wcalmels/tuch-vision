# FlowCert-style validation — 0.5.0

Core 0.2.1 (441988db084e640a29461a59ee859d57946e1733), Linux, Python 3.12.16,
Tesseract 5.5.0 English, DejaVuSans.ttf. 34/34 adapter tests (23 inherited +
11 new) passed, including adaptive end-to-end, policy hash, fallback, original
preservation, other-language bypass and explicit activation.
Five original core function checks re-run via direct harness, not pytest.

Fixed calibration: 24 synthetic images, seven candidates, seed 501.
Promotion gate: group n >= 3, mean absolute CER gain >= 0.02, no calibration
case regresses > 0.10; blank retains original. Selected contrast_sharp for soft.
Policy serialized before holdout (seed 502, 24 distinct texts/degradation configs).
Frozen policy SHA256: c01564313e1298f6d9d63e05f6ec24a554af45ee9fd019b4f93b97b225339bf9.
Holdout macro mean CER 21.855982% -> 17.843637% (18.3581% relative drop).
Macro mean WER 37.5% -> 34.375%. 1 improved, 23 equal, 0 worse.
Mean observed latency ~0.098s -> 0.118s, platform-specific.
Only one case improved: empty original -> partly correct transcription.
Policy is experimental; no evidence of general superiority. No retuning on holdout.
Prior V0.4 benchmark retained separately (different dataset, not comparable directly).
FlowCert-style evidence, not actual FlowCert runtime. CONDITIONAL classification.
