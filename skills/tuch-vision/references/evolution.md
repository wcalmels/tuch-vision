# TUCH-Vision 0.9.0 — controlled adaptive strategy registry
A bounded candidate library, not autonomous model training. The first candidate is a horizontal ink-band coverage observer, independent of the OCR text recognition process but not an independent OCR model. It can suggest review where the selected OCR text has fewer lines than the image. It cannot assert that a band is text, change the transcription, or clear an existing warning. Skew, graphics, inverted backgrounds and low-contrast text can produce errors. Shadow diagnostics are optional and not included in baseline status.

The development and held-out synthetic fixtures are generated from different fixed seeds. Both use the same six families and two explicitly specified font files. The policy and acceptance gate are fixed before execution; no parameter selection from the held-out split. At least two newly detected erroneous transcriptions and zero newly flagged correct transcriptions per split, no cleared warnings, and no extra OCR calls. The policy is deliberately conservative. A synthetic pass is not production approval or real-world validation.

The actual TADE RC2 candidate metadata gate and FlowCert canonical SHA-256 primitive are optional local trusted dependencies; no source redistribution. The proposal itself is a fixed Vision template, not a TADE-generated mathematical discovery. FlowCert is used for digest integrity, not scientific certification. PhiCS still scores editorial channels only with an approved baseline; it is not applied to OCR geometry.

```bash
python scripts/evolve.py evaluate --fonts /trusted/font1.ttf /trusted/font2.ttf --out new-registry.json
python scripts/evolve.py verify new-registry.json
python scripts/evolve.py evaluate --fonts /trusted/font1.ttf /trusted/font2.ttf --prior new-registry.json --out next-registry.json
```

Evaluation creates a new registry file (never overwrites). Each result includes the candidate/version, seeds, font digests, backend version, ground truth, OCR, per-case metrics, TADE metadata, FlowCert digest and previous-record hash. Verification checks linkage, summaries, numeric evidence and decision consistency; not a signature/authentication system. A registry can be rewritten by someone who controls it; preserve trusted snapshots externally. Repeating the same evidence is rejected as a duplicate. No automatic promotion, generated code, downloads, or manuscript learning. Use trusted local modules only. Independent real-world ground truth and human approval required for future activation.
