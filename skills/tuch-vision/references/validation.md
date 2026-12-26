# FlowCert-style validation — V0.7.0

Core 0.2.1 commit 441988db084e640a29461a59ee859d57946e1733. Linux Python 3.12.16,
Tesseract 5.5.0 English. 57/57 adapter tests passed (45 inherited + 12 new).
Five original core functions re-run via direct harness, not pytest.
Frozen policy SHA256 3ae40689fa32075d5fe72f90325f6c0b76b08c1fc73b4726d3ab9172ad38f7e7.
42 synthetic challenge cases, seed 704, two Liberation fonts. Policy held fixed.
Mean CER: baseline 23.6663469%; V0.6 17.8409113%; V0.7 17.8409113%.
WER: 32.8571% baseline, 24.2857% V0.6/V0.7.
Exact: baseline 21/42, V0.6/V0.7 28/42. 10 better vs baseline, 32 equal, 0 worse.
Relative V0.6: 0 improved, 42 equal, 0 worse.
Review confusion matrix: error flagged 12, error unflagged 2, correct flagged 3,
correct unflagged 25. Recall for any nonzero CER error 85.714%; precision 80%.
Two numeric disagreement alerts. Unflagged exact 25/27 (92.59%), not guaranteed.
Mean calls 2.643 -> 3; max calls 4. Mean seconds 0.296 -> 0.326 on this run.
No automatic promotion; correlated routes, synthetic-only, no Spanish or
real-world validation. Baseline plain text vs TSV reconstructed text distinction.
Actual FlowCert/TADE/PhiCS not executed. Classification CONDITIONAL.

## V0.8.0 actual external-engine execution
67/67 adapter tests (57 inherited + 10 new) and five original core smoke functions passed. Six synthetic integration checks using real engines passed. Four chapters, three approved reference files; 20 channel observations, 1 chapter marked review, 3 channel flags. Initial repeatability test failed due to PhiCS legacy NumPy RNG; explicit seed and restoration fixed it. Repeat matched all returned engine evidence and digest on this environment. The real FlowCert hash primitive matched the independent SHA-256 implementation; TADE RC2 accepted candidate metadata only (production_authorized=false). No real manuscript, OCR accuracy improvement, calibration, autonomous learning or scientific certification established. See engine-results.json.

## V0.9.0 actual execution
80/80 adapter tests (67 inherited + 13 new), six inherited synthetic real-engine integration checks and five original core smoke functions. First candidate frozen before evaluation, 48 generated fixtures in two disjoint 24-image splits (same template families/fonts, distinct seeds). Baseline review flagged 4/16 erroneous texts across both splits; coverage challenger flagged 16/16 with 0 new false positives among 32 exact texts. Six additional errors caught per split; 22/24 applicable per split. 110 baseline OCR calls total; coverage adds zero calls. Identical transcription/CER (14.0931% mean per split); only warning detection changed. TADE candidate contract and FlowCert evidence hash actually executed; synthetic gate PASS, production_authorized=false. Initial run failed at font hashing due to incorrect file path; fixed path and preflight, unchanged candidate thresholds and fixture parameters. Registry verified; hash chain is neither signature nor tamper-proof storage. Synthetic template families are shared between splits; real manuscript data, varied languages and independent external validation remain pending.

## V0.10.0 actual execution
95/95 adapter tests (80 inherited + 15 new), 6/6 inherited real-engine checks, five original core smoke functions, plus CLI recovery review/non-replacement integration check. New 48 synthetic fixtures, 24 per split, distinct seeds and disjoint font pairs, same eight families. Fixed gate before running. Development: mean CER 17.6458% -> 1.3889%, 10 improved, 14 equal, zero worsened, exact 11 -> 21. Held-out: 17.4216% -> 2.2064%, 9 improved, 15 equal, zero worsened, exact 11 -> 20. Pooled mean CER 17.5337% -> 1.7976% (89.75% relative reduction). 19 suggestions, 19 improvements, no worsened text; 41/48 exact vs 22/48 baseline. Baseline 132 OCR route attempts; candidate 97 additional attempts, max six per image, average 2.02 added attempts across 48. Candidate strategy is a fixed recombination, not autonomously generated. Real TADE dependency metadata gate and FlowCert digest executed. SYNTHETIC_GATE_PASS, production_authorized=false. Text suggestions are separate, baseline transcription is never altered. No real-world documents, non-English validation, independent OCR engine, or production authorization. Historical V0.9 record preserved with actual two-record hash chain.

## V0.11.0 actual execution
110/110 adapter tests (95 inherited + 15 new), 6/6 inherited real-engine regressions, five original core smoke functions, CLI shared-cache and review/non-replacement check. First run stopped on missing PIL Image import; corrected that import and explicit OCR-attempt accounting, no change to fixed gate, fixtures or strategy thresholds. 48 new synthetic cases, disjoint seeds/font pairs, shared repeated/unique/graphic families. Development extra attempts 64 -> 58 (-9.375%); held-out 60 -> 48 (-20%). Pooled 124 -> 106 (-14.516%); 142 common baseline attempts unchanged; overall 266 -> 248 (-6.767%). 12 exact-raster cache hits, six prefix-pruned cases, zero suggestion differences (20 suggestions each), 30/48 exact each, mean CER 12.7572% each. These are paired results on a new corpus, not comparable to V0.10 historical CER. Gate REJECTED_BY_GATE: development savings below predeclared 10% threshold. No post-hoc threshold change. Retain V0.10 default; V0.11 only optional shadow diagnostic. Real TADE candidate contract + FlowCert evidence digest, PhiCS unchanged editorial-only. Three-record registry verified. No real-world/multilingual validation, runtime speed or monetary savings claim. CLI duplicate-input diagnostic separately yielded 8 -> 4 extra attempts; not included in benchmark.
