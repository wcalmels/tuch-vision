# TIAE V0.18 — independent audit kernel (pre-beta)
Stdlib-only default; no TUCH-Vision imports, OCR, or network. Explicit evidence
manifest and rule-pack JSON. Source ID, file within approved root and expected
SHA-256; claim ID/key, kind (text/decimal), unit (null for text, scalar, t, kg, m3,
unit, trip, hour, CLP, USD, EUR or currency/unit), value string, source IDs,
declared locator, extractor ID, observed/unresolved state. Missing claims and
unresolved state cause abstention. Multiple claims with same key must agree
exactly after decimal normalization; even agreement does not imply independent
evidence. Malformed schemas, unsupported units, duplicate IDs/JSON keys, traversal
and symlinks reject. Hash mismatch or missing source abstains for dependent rules.
Rules: eq (2 same-typed values), lte (2 decimal values same units), sum_eq (first
n-1 same-unit operands sum to last), mul_eq (first two multiply to last; scalar
or quantity x price per unit = money). No expressions, eval, executable policy,
unit conversion, implicit tolerances, tax logic or inferred document linkage.
Rule configuration is operator trusted, and must be reviewed. PASS means the
specified rule holds on submitted claims; FAIL means it does not; ABSTAIN means
insufficient/incompatible evidence. Neither source hash nor receipt proves
the values are found at the claimed locator, correct, complete or authentic.
    python scripts/tiae.py run --project /approved/root --manifest evidence.json --rules rules.json --out audit.json
    python scripts/tiae.py verify --project /approved/root --report audit.json --expected previously_trusted_sha256
Verification checks digest only; without an independently trusted anchor a
rewritten report/digest pair cannot be detected. No signatures or immutable
storage. Source-to-claim-to-rule graph includes declared provenance edges.
A receipt is deterministic for equivalent input at fixed version without optional engines.
Optional --engines imports approved local FlowCert and TADE only for digest and
candidate metadata; PhiCS not applied to uncalibrated domain.
Adapter: tiae_adapters.py --project /approved/root --report semantic.json --mapping mapping.json --out evidence.json.
Mapping is JSON object from semantic doc IDs to original file paths. Exact IDs
required, source digest required. Report with issue/status review maps claims
unresolved, and both report and original files pinned. External extraction tools
can produce generic evidence JSON; no actual third-party integration yet.
Keep reports private: observed claim values and locator metadata are included.
No automatic payment or deployment, no statutory audit certification.
