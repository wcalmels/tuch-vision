"""Build a portable skill ZIP with SKILL.md at root."""
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo
import argparse

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("output", type=Path)
args = parser.parse_args()
root = Path(__file__).resolve().parents[1]
names = ["SKILL.md", "LICENSE", "scripts/audit.py", "scripts/ocr_local.py", "scripts/render_report.py",
         "scripts/bootstrap.py", "scripts/pilot.py", "scripts/docintel.py", "scripts/semantic.py", "scripts/visual.py", "scripts/tiae.py", "scripts/tiae_adapters.py", "scripts/benchmark_tiae.py", "references/tiae.md", "references/tiae-results.json", "references/tiae-evidence-example.json", "references/tiae-rules-example.json", "scripts/benchmark_visual.py", "references/visual.md", "references/visual-results.json", "references/visual-manifest-example.json", "references/market-positioning.md", "scripts/benchmark_semantic.py", "references/semantic.md", "references/semantic-results.json", "references/semantic-manifest-example.json", "scripts/benchmark_docintel.py", "references/docintel.md", "references/docintel-results.json", "references/docintel-manifest-example.json", "scripts/benchmark_pilot.py", "references/commercial.md", "references/pilot-manifest-example.json", "references/pilot-results.json", "scripts/engines.py", "scripts/strategy.py", "scripts/recovery.py", "scripts/selector.py", "scripts/insight.py", "scripts/supervisor.py", "scripts/benchmark_supervisor.py", "references/supervisor.md", "references/supervisor-registry.json", "scripts/benchmark_insight.py", "references/insight.md", "references/insight-registry.json", "scripts/benchmark_selector.py", "references/selector.md", "references/selector-registry.json", "scripts/benchmark_recovery.py", "references/recovery.md", "references/recovery-registry.json", "scripts/evolve.py", "references/evolution.md", "references/strategy-registry.json", "scripts/benchmark_engines.py", "references/engines.md", "references/engine-results.json", "scripts/benchmark_ocr.py", "scripts/adaptive.py", "scripts/multipath.py","scripts/observer.py","scripts/benchmark_observer.py","references/observer-policy.json","references/observer-results.json","references/observer-registry.json", "scripts/benchmark_multipath.py", "references/multipath-policy.json", "references/multipath-results.json", "scripts/benchmark_adaptive.py", "references/adaptive-policy.json", "references/adaptive-results.json", "references/ocr-benchmark.json", "references/usage.md",
         "references/release.md", "references/validation.md"]
with ZipFile(args.output, "x") as archive:
    for name in names:
        info = ZipInfo(name, date_time=(2026, 12, 26, 0, 0, 0))
        info.compress_type = ZIP_DEFLATED
        archive.writestr(info, (root / name).read_bytes())
with ZipFile(args.output) as archive:
    assert archive.testzip() is None
print(args.output)
