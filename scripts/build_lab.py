#!/usr/bin/env python3
"""Assemble sugarscape_lab.html: GSAP + engine.js injected into lab_template.html.

Keeping the page a single self-contained file (works from file://, offline,
zero network) means dependencies are inlined rather than loaded from a CDN.
GSAP core is fetched once into scripts/vendor/ and committed with the repo;
its license header is preserved in the minified file.
"""
import pathlib

here = pathlib.Path(__file__).resolve().parent   # resolve(): stable under symlinked cwd
root = here.parent

template = (here / "lab_template.html").read_text()
engine = (here / "engine.js").read_text()

gsap_path = here / "vendor" / "gsap.min.js"
if not gsap_path.exists():
    raise SystemExit(
        f"missing {gsap_path} -- fetch it once:\n"
        "  curl -fsSL https://cdn.jsdelivr.net/npm/gsap@3.13.0/dist/gsap.min.js"
        " -o scripts/vendor/gsap.min.js"
    )
gsap = gsap_path.read_text()

assert template.count("/*__ENGINE__*/") == 1, "engine marker missing or duplicated"
assert template.count("/*__GSAP__*/") == 1, "gsap marker missing or duplicated"
html = template.replace("/*__GSAP__*/", gsap).replace("/*__ENGINE__*/", engine)

out = root / "download" / "sugarscape_lab.html"
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text(html)
print(f"wrote {out} ({len(html) / 1024:.0f} KB)")
