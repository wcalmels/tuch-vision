# FlowCert-style validation — V0.6.0

Core 0.2.1 commit 441988db084e640a29461a59ee859d57946e1733. Linux Python 3.12.16,
Tesseract 5.5.0 English. 45/45 adapter tests passed (34 inherited + 11 new).
Five core original test functions re-run direct harness (not pytest).
Fixed policy hash bd12a95a8d80f4c6b710952c719e398ef12811faab13b82fb823b2e870edc091.
36 synthetic cases, seed 603, DejaVuSerif and DejaVuSansMono fonts; distinct
texts and parameters from V0.5. No policy optimization on this set.
Macro CER: original 15.4200%; V0.5 14.7256%; V0.6 10.8965%.
Macro WER: original 31.2963%; V0.5 28.9815%; V0.6 19.6296%.
Vs original: 7 better, 29 equal, 0 worse. Vs V0.5: 5 better, 30 equal, 1 worse.
Exact: 22/36 original, 22/36 V0.5, 25/36 V0.6. Mean attempts 2.25, max 4.
Observed mean seconds: 0.106/0.123/0.280 (platform-specific, single run).
Regression challenge-blur-5: confidence gate selected contrast_sharp_scale2;
worse than V0.5 contrast_sharp. No retuning after evaluation.
Mixed degradation unchanged, native TSV reconstruction differs from plain OCR;
confidence not correctness. Real documents, Spanish, platform/agent tests and
PhiCS not validated. Classification CONDITIONAL. FlowCert-style evidence only.
