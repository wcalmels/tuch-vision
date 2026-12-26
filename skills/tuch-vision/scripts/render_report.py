"""Render audit Markdown as self-contained, printable HTML, treating source as data."""
from __future__ import annotations
from html import escape
import argparse
from pathlib import Path
import re

CSS = """@page{size:A4;margin:18mm}*{box-sizing:border-box}body{background:#eef2f6;color:#18263a;font:15px/1.55 system-ui,sans-serif;margin:0}main{max-width:880px;margin:32px auto;background:white;padding:44px 52px;border-top:6px solid #087f82;border-radius:4px;box-shadow:0 8px 32px #162a4014}header{border-bottom:1px solid #d7e1eb;padding-bottom:18px;margin-bottom:24px}.brand{font-size:12px;letter-spacing:.15em;color:#087f82;font-weight:bold}h1{font-size:30px;line-height:1.2}h2{font-size:21px;color:#17475d;margin-top:30px}h3{font-size:17px}table{border-collapse:collapse;width:100%;font-size:13px;margin:18px 0;table-layout:fixed}td,th{border:1px solid #d9e2ec;padding:8px;text-align:left;overflow-wrap:anywhere}th{background:#e9f4f4}pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#f3f6fa;padding:12px;border-left:3px solid #087f82}p,li{overflow-wrap:anywhere}footer{margin-top:30px;border-top:1px solid #d7e1eb;font-size:12px;color:#516477;padding-top:16px}@media print{body{background:white}main{margin:0;padding:0;box-shadow:none;border-radius:0}h2,h3{break-after:avoid}tr{break-inside:avoid}}@media(max-width:600px){main{margin:0;padding:24px}}"""


def render(raw):
    out = []
    lines = raw.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i]
        if line.startswith("<!--") and line.endswith("-->"):
            out.append("<p class='meta'>" + escape(line[4:-3].strip()) + "</p>")
        elif line.startswith("    "):
            block = []
            while i < len(lines) and lines[i].startswith("    "):
                block.append(lines[i][4:]); i += 1
            out.append("<pre>" + escape("\n".join(block)) + "</pre>")
            continue
        elif line.startswith("|") and i + 1 < len(lines) and re.fullmatch(r"[|:\- ]+", lines[i+1]):
            def cells(s):
                return s.strip().strip("|").split("|")
            out.append("<table><thead><tr>" + "".join("<th>"+escape(c.strip())+"</th>" for c in cells(line)) + "</tr></thead><tbody>")
            i += 2
            while i < len(lines) and lines[i].startswith("|"):
                out.append("<tr>" + "".join("<td>"+escape(c.strip())+"</td>" for c in cells(lines[i])) + "</tr>")
                i += 1
            out.append("</tbody></table>")
            continue
        elif re.match(r"^#{1,3} ", line):
            level = len(line)-len(line.lstrip("#"))
            out.append(f"<h{level+1}>"+escape(line[level+1:])+f"</h{level+1}>")
        elif line.startswith("- "):
            out.append("<p>• " + escape(line[2:]) + "</p>")
        elif line:
            out.append("<p>"+escape(line)+"</p>")
        i += 1
    return ("<!doctype html><html lang='en'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>"
            "<meta http-equiv='Content-Security-Policy' content=\"default-src 'none'; style-src 'unsafe-inline'\">"
            "<title>TUCH-Vision | Audit report</title><style>"+CSS+"</style></head><body><main><header>"
            "<div class='brand'>TUCH SYSTEMS / VISION</div><h1>Document &amp; Visual Audit</h1>"
            "<p>Technical findings · local-first · not a certification</p></header>"
            +"".join(out)+"<footer>TUCH-Vision Skill 0.13.0 · Verify all findings before use.</footer></main></body></html>")


def main():
    from audit import inside, file_limit
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--project", required=True)
    p.add_argument("--input", required=True)
    p.add_argument("--out", required=True)
    a = p.parse_args()
    root = Path(a.project).resolve(strict=True)
    source = inside(root, a.input)
    target = inside(root, a.out, exists=False)
    file_limit(source)
    if source.suffix.lower() != ".md" or target.suffix.lower() != ".html":
        p.error("expected Markdown input and new HTML output")
    if source.stat().st_size > 5 * 1024 * 1024:
        p.error("report exceeds 5 MiB")
    with target.open("x", encoding="utf-8") as f:
        f.write(render(source.read_text(encoding="utf-8")))
    print(target)


if __name__ == "__main__":
    main()
