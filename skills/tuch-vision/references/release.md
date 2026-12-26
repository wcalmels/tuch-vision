# TUCH-Vision Skill 0.3.0 — Community candidate

Independent portable adapter for TUCH-Vision 0.2.1. The existing MIT core and
public API remain unchanged. This skill is also MIT; no proprietary code is
included. Paid extensions should live in a separate controlled repository with
explicit licensing.

Scope: figure checks, screenshot checks, DOCX TOC audits, declared editorial
progress, dependency diagnostics. Source documents are not edited; reports
are newly created. Extracted DOCX media use a temporary directory. OCR is opt-in.
PhiCS and spectral integration are disabled by design pending trusted deployment
and end-to-end tests. Visual and manuscript checks are heuristic.

Safety: path containment and symlink checks, conservative byte/pixel/count
limits, exclusive output creation; not a security sandbox, no race-proof
filesystem protection, no assurance against parser or dependency vulnerabilities.
Use trusted data and a dedicated environment. No handling of PDFs, cloud
accounts, payments, or subscriptions. No automatic publication.

Distribution: zip the contents of this skill folder (SKILL.md at ZIP root).
Marketplace acceptance and target-agent execution require separate verification.
Suggested listing: TUCH Vision — Manuscript & Screenshot Audit.
Audience: authors, researchers, editorial and software QA teams.
Proposed price: free for community beta; future paid features subject to validation.
