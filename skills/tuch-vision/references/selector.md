# TUCH-Vision 0.11.0 — resource-aware recovery selector
Optional `--selector-shadow` with `--observer --ocr` is an alternative to `--recovery-shadow`. English-only. Same geometric applicability gate, exact unique ordered insertion, two-route consensus and 75 confidence threshold as V0.10. Candidate suggestions always require review; baseline OCR preserved. Selector adds two bounded optimizations:
- Prefix feasibility checks reject a partial band transcription if no completion could preserve the baseline with exactly one insertion. Final first-route hypothesis must have unique insertion before second-route corroboration.
- A per-audit 128-entry LRU cache stores only successful OCR invocation results under a SHA-256 key for the exact transformed raster, language and route. No approximate image match, no persisted document text, no cache reuse across audits, no cached exceptions. Text values >4096 chars are not cached. Assumes trusted stable local OCR environment and deterministic results for identical raster/config. Cache hits still contribute two-route evidence from distinct transformations; neither route is independent evidence of truth.

Synthetic efficiency benchmark: 24 distinct images per split, different seeds and disjoint font pairs, shared eight template families including repeated and unique text, no real-world data. Fixed gate: zero suggestion differences from V0.10 and >=10% reduction in additional OCR attempts on each split. Total baseline OCR attempts unchanged. Savings depend on repeated exact raster bands and invalid prefixes; no runtime speed claim. Do not activate production automatically even on PASS. Synthetic TADE metadata and actual FlowCert digest, historical V0.9 and V0.10 registry records preserved. PhiCS editorial only. No redistribution of private engine source.

```bash
python scripts/audit.py screens --project /authorized/book --input screenshots --out review.md --ocr --observer --selector-shadow
python scripts/benchmark_selector.py --fonts /trusted/dev1.ttf /trusted/dev2.ttf /trusted/held1.ttf /trusted/held2.ttf --prior references/recovery-registry.json --out new-selector-registry.json
python scripts/evolve.py verify new-selector-registry.json
```
