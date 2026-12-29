#!/usr/bin/env python3
"""Inject engine.js into lab_template.html -> download/sugarscape_lab.html."""
import pathlib

here = pathlib.Path(__file__).parent
root = here.parent

template = (here / "lab_template.html").read_text()
engine = (here / "engine.js").read_text()

assert template.count("/*__ENGINE__*/") == 1, "engine marker missing or duplicated"
html = template.replace("/*__ENGINE__*/", engine)

out = root / "download" / "sugarscape_lab.html"
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text(html)
print(f"wrote {out} ({len(html) / 1024:.0f} KB)")
