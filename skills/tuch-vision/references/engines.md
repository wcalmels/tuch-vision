# Optional local TUCH engine integration — v0.8.0

The default audit remains independent and unchanged. Only use `--engines` after the operator authorizes trusted external local Python modules. No engine is bundled or installed automatically. The interpreter's module search path must be configured by the operator, never by manuscript content. This is trusted-code execution, not a sandbox.

- FlowCert: `flowcert.receipts.sha256` computes the digest of structured evidence; an independent standard-library implementation crosschecks it. This is not FlowCert's scientific receipt schema or signature.
- TADE 1.0 RC2: `discovery.candidate_contract` from the separate FlowCert 7.1 / TADE RC2 distribution gates a proposed review candidate. It does not run the proposed tests, learn, synthesize code or authorize production.
- PhiCS: `phics.phics.PhiCS` from Sentinel Edge; actual per-channel recall against medians of at least three approved chapter files; independent model per observation, seed 42 (including NumPy legacy RNG, restored afterwards; single-threaded CLI), lattice 10, encoding 128, two steps, no probe noise. Fidelity < 0.998 or anomaly > 0.5 triggers review, experimental thresholds not calibrated for publishing. Approved files are an editorial baseline, not independent truth; no score when missing. No OCR PhiCS yet. Spectral disabled.
- Missing imports, exceptions and digest mismatches are explicitly recorded; no healthy defaults. The requested health audit requires review if PhiCS cannot execute. No engine can clear a review flag. The flowcert digest does not hash final report bytes: it covers the pre-engine Markdown hash and the structured TADE/PhiCS results. Returned JSON includes evidence, digest and module file hashes; it is not a digital signature.
- No text, paths, chapter names or full manuscript sent to external modules; PhiCS gets normalized scalars, TADE fixed metadata, FlowCert structured counts/digests. Trusted modules can still access the local process environment; never use untrusted modules.

Example (after trusted installations):
```bash
python scripts/audit.py health --project /authorized/book --out audit-v08.md --engines
python scripts/audit.py screens --project /authorized/book --input screens --out screens-audit-v08.md --ocr --observer --engines
```

The public skill license does not grant redistribution rights to separate engines. The core stays 0.2.1; default workflow is unchanged. See engine-results.json for synthetic integration evidence only.
