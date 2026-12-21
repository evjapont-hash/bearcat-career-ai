"""HTML → PDF. Primary: Playwright Chromium (run in a child process so it works no
matter which asyncio loop uvicorn uses on Windows). Fallback: xhtml2pdf (pure Python).

`render_first_fitting(variants, out)` renders HTML variants in order (largest font
first) and keeps the first one that fits on a single page.
"""

import io
import json
import logging
import subprocess
import sys
import tempfile
from pathlib import Path

from pypdf import PdfReader

log = logging.getLogger(__name__)

_CHILD = r"""
import json, sys
from pathlib import Path
from playwright.sync_api import sync_playwright
from pypdf import PdfReader
variants, out = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")), sys.argv[2]
with sync_playwright() as p:
    b = p.chromium.launch()
    page = b.new_page()
    chosen, pages = len(variants) - 1, None
    for i, html in enumerate(variants):
        page.set_content(html, wait_until="load")
        pdf = page.pdf(format="Letter", print_background=True, margin={"top":"0.45in","bottom":"0.45in","left":"0.55in","right":"0.55in"})
        import io
        pages = len(PdfReader(io.BytesIO(pdf)).pages)
        if pages == 1 or i == len(variants) - 1:
            Path(out).write_bytes(pdf); chosen = i; break
    b.close()
print(json.dumps({"variant": chosen, "pages": pages}))
"""


def _playwright(variants: list[str], out: Path) -> dict:
    with tempfile.TemporaryDirectory() as td:
        vf = Path(td) / "variants.json"
        vf.write_text(json.dumps(variants), encoding="utf-8")
        script = Path(td) / "render.py"
        script.write_text(_CHILD, encoding="utf-8")
        proc = subprocess.run([sys.executable, str(script), str(vf), str(out)], capture_output=True, text=True, timeout=120)
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip().splitlines()[-1] if proc.stderr.strip() else "playwright failed")
    return json.loads(proc.stdout.strip().splitlines()[-1])


def _xhtml2pdf(variants: list[str], out: Path) -> dict:
    from xhtml2pdf import pisa

    for i, html in enumerate(variants):
        buf = io.BytesIO()
        res = pisa.CreatePDF(html, dest=buf)
        if res.err:
            continue
        pages = len(PdfReader(io.BytesIO(buf.getvalue())).pages)
        if pages == 1 or i == len(variants) - 1:
            out.write_bytes(buf.getvalue())
            return {"variant": i, "pages": pages}
    raise RuntimeError("xhtml2pdf could not render the resume")


def render_first_fitting(variants: list[str], out: Path) -> dict:
    try:
        info = _playwright(variants, out)
        info["engine"] = "playwright"
        return info
    except Exception as e:
        log.warning("Playwright PDF failed (%s). Run `python -m playwright install chromium`. Falling back to xhtml2pdf.", e)
    info = _xhtml2pdf(variants, out)
    info["engine"] = "xhtml2pdf"
    return info
