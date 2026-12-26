# TUCH-Vision Skill 0.4.0 — Community engineering candidate

Core 0.2.1 unchanged; MIT skill, separated from any future proprietary modules.

New: native Tesseract OCR, language and dependency diagnostics, per-image OCR
status, isolated installation plan with explicit apply, escaped printable HTML,
reproducible OCR benchmark (ten synthetic examples), packaging script and tests.
Core structural checks remain separate from native OCR. The benchmark compares
recognized text against fixed ground truth by whitespace-normalized CER and WER;
no superiority over Tesseract is claimed (TUCH uses Tesseract itself). No
scientific, accessibility, or publication certification. No account or payment
features. PhiCS and spectral scoring still disabled; require a trusted dependency
and a dedicated validation of backend outputs (including failure paths).

Security: project path checks, symlink checks, size limits, new-file creation,
no shell for native OCR, HTML escaping and CSP. Not a sandbox, no race-proof
filesystem containment or parser security guarantee. Trusted data only.
Install needs network and approval; no clean install validation on this host.
Agent host compatibility and marketplace scanning are unverified.

Distribution: archive contents have SKILL.md at root. A free community beta is
recommended before Professional paid launch. No actual marketplace listing.
