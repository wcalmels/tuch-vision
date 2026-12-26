# TUCH-Vision Skill 0.6.0 — experimental multipath candidate

Preserves core 0.2.1, V0.5 frozen policy, original OCR and prior evidence.
New fixed multi-route policy TV06-MP-01, native Tesseract TSV confidence,
sequential image transforms, confidence-gain/coverage gate, original-first
baseline, maximum four OCR calls, temporary images, trace and policy SHA256.
No online learning and no comparison to ground truth in inference. Confidence
is not calibrated correctness; one regression against V0.5 is observed.
V0.6 does not replace V0.5 or baseline. Opt-in only.

Fresh 36 synthetic challenge images, seed 603, six degradation families,
two fonts different from V0.5. V0.6 improves macro CER against baseline and
V0.5 but adds latency. No retuning on this test. The comparison involves native
Tesseract plain text for original/V0.5 vs TSV reconstructed text for V0.6; this
can contribute to differences even when original route is selected. The test
is not a real-document nor multilingual benchmark. English-only routes.
No actual FlowCert, TADE or PhiCS integration; evidence-oriented method only.
No clean-install, agent or marketplace certification. No commercial listing.
