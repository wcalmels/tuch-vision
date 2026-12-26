# TUCH-Vision 0.10.0 — bounded adaptive OCR recovery
The first recombination uses the validated V0.9 geometry coverage guard and two local contrast/scale OCR paths per visible text band. English-only; dark ink on light background; original image max 1600x1200 for recovery, maximum three bands and exactly one possible omitted line. No arbitrary code generation, text synthesis, target-fitting, or model training. Two paths use the same OCR engine and are correlated, not independent witnesses.

The candidate must recognize each band as a single line with confidence >=75 and exact normalized agreement between paths. The original nonempty lines must be a unique ordered exact subsequence of the candidate; no original line changed or deleted, no ambiguous insertion. Max six added route attempts per image (baseline observer max four, total max ten). If any condition fails, abstain. Candidate text is displayed separately as unverified and original OCR preserved; candidate suggestions require human review. No automatic substitution, production authorization or real-world validation.

The synthetic benchmark uses two distinct seeds and disjoint font pairs, eight shared fixture families, three instances each. The fixed acceptance gate requires at least two improved texts per split and zero worsened texts. The historical V0.9 registry record is preserved verbatim and the recovery result appended with its predecessor hash. Actual TADE metadata gate checks dependency on V0.9, actual FlowCert digest covers evidence. Neither certifies accuracy; PhiCS remains editorial only. No private engine source redistributed. Hash chain detects untrusted changes only relative to a trusted saved head, not a signature.

```bash
python scripts/audit.py screens --project /authorized/book --input screenshots --out review.md --ocr --observer --recovery-shadow
python scripts/benchmark_recovery.py --fonts /trusted/dev1.ttf /trusted/dev2.ttf /trusted/held1.ttf /trusted/held2.ttf --prior references/strategy-registry.json --out new-recovery-registry.json
python scripts/evolve.py verify new-recovery-registry.json
```
