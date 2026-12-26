# TUCH-Vision Skill 0.5.0 — adaptive engineering candidate

Core 0.2.1 remains unchanged (MIT). V0.4 features retained. New opt-in frozen
selector with image-feature classification, seven candidate treatments, conservative
promotion gate, independent synthetic holdout, temporary image processing,
original fallback on empty/failure, treatment and policy digest traceability.
No continual training on customer files; no reference text used at inference.
English only, dark text on light background. Other languages bypass adaptive
processing. This is a small discrete policy, not a deep learning model.

Calibrated treatment: contrast plus sharpening for feature group soft.
All other groups retain original. The selector's low-contrast/blank group can
include small text; tiny and normal had no calibration samples assigned.
See adaptive-policy.json and adaptive-results.json for full evidence.
24 holdout images: one improved, 23 tied, zero worsened; improvement concentrated
in one previously empty OCR case. A single improvement is not a robustness proof.
Policy deliberately held experimental despite gain; no auto-promotion.
Synthesized repeated font and template limit generalization.

Safety: original files unchanged, bounded transformed images and fixed OCR timeout,
no shell, no external data transmission by adapter. Not a sandbox.
No actual FlowCert or TADE engine executed; evidence-oriented methodology only.
PhiCS and spectral remain disabled, installation/marketplace/agent execution
and independent real document benchmarks pending. No paid listing.
