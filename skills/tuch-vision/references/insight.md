# TUCH-Vision 0.12.0 — resource-budgeted algorithmic insight
Experimental risk-first staged recovery, English only. The V0.10 recovery is the qualifying dependency; V0.11 failed the preset efficiency gate, and its negative record is referenced by hash as evidence, not promoted as a dependency. The new candidate reuses the fixed coverage guard, exact-raster cache primitive and OCR routes. No autonomous training.

For an applicable single-omission image with at most three bands, rank bands by lower contrast then smaller ink height. Scout each band with the first contrast/scale route. At each observation, check whether any one-insertion template can preserve the original text given the sparse observations. If impossible, abstain before corroboration. Only once a complete unique insertion exists, corroborate all bands, lowest scout confidence first, using the second route. Same two-route exact consensus, threshold 75, no changed/deleted original lines. Both routes use the same OCR model and may agree on an error. Cache remains 128 entries, exact transformed raster keys, per audit only.

The budget is an explicit integer from 0 to 6 additional OCR attempts per image (default 6). Cached results do not consume new OCR attempts. Budget exhaustion never returns a partial suggestion, marks review. Other abstentions preserve baseline and existing review. Baseline OCR budget remains max four calls. The staged policy allocates budget based on geometry and uncertainty but no probabilistic calibration.

Synthetic gate frozen before running: zero suggestion differences vs V0.10 and >=10% additional-attempt savings per split; same criterion as rejected V0.11. 48 distinct images across two seeds, disjoint font pairs, shared eight fixture families. Also measure V0.11 and a separate four-call counterfactual, including lost suggestions. These are paired same-corpus comparisons, not real-world throughput, cost or multilingual validation. Actual TADE checks candidate metadata and dependency on V0.10; actual FlowCert hashes evidence; PhiCS editorial only. Historical records preserved. Hash chain not a signature. No auto-promotion, no private engine code shipped.

```bash
python scripts/audit.py screens --project /authorized/book --input screenshots --out review.md --ocr --observer --insight-shadow --insight-budget 4
python scripts/benchmark_insight.py --fonts /trusted/dev1.ttf /trusted/dev2.ttf /trusted/held1.ttf /trusted/held2.ttf --prior references/selector-registry.json --out new-insight-registry.json
python scripts/evolve.py verify new-insight-registry.json
```
