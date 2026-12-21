"""PDF → text, with two-column detection (LinkedIn "Save to PDF" exports use a sidebar)."""

import logging
import re
from pathlib import Path

log = logging.getLogger(__name__)


def _page_text_two_column(page) -> tuple[str, str] | None:
    """Return (sidebar, main) if the page has a clear left sidebar, else None."""
    words = page.extract_words(keep_blank_chars=False, use_text_flow=False)
    if len(words) < 20:
        return None
    w = page.width
    best = None
    for frac in (0.28, 0.30, 0.32, 0.34, 0.36):
        split = w * frac
        left = [x for x in words if x["x1"] <= split]
        right = [x for x in words if x["x0"] >= split]
        crossing = [x for x in words if x["x0"] < split < x["x1"]]
        if len(left) >= 5 and len(right) >= 10 and not crossing:
            best = split
            break
    if best is None:
        return None
    side = page.crop((0, 0, best, page.height)).extract_text() or ""
    main = page.crop((best, 0, w, page.height)).extract_text() or ""
    return side, main


def extract_pdf_text(path: str | Path, *, detect_columns: bool = False) -> str:
    path = Path(path)
    try:
        import pdfplumber

        sidebar_parts, main_parts = [], []
        with pdfplumber.open(path) as pdf:
            for page in pdf.pages:
                cols = _page_text_two_column(page) if detect_columns else None
                if cols:
                    sidebar_parts.append(cols[0])
                    main_parts.append(cols[1])
                else:
                    main_parts.append(page.extract_text() or "")
        text = "\n".join(main_parts)
        if sidebar_parts:
            # Sidebar (Contact / Top Skills / Certifications) goes first, clearly separated.
            text = "\n".join(sidebar_parts) + "\n\n=== MAIN ===\n" + text
        if text.strip():
            return _clean(text)
    except Exception as e:  # pragma: no cover — fall through to pypdf
        log.warning("pdfplumber failed on %s: %s", path.name, e)

    from pypdf import PdfReader

    reader = PdfReader(str(path))
    return _clean("\n".join((p.extract_text() or "") for p in reader.pages))


_CID_RE = re.compile(r"\(cid:\d+\)")


def _clean(text: str) -> str:
    # Unmapped glyphs (usually bullet symbols) come out as "(cid:127)" — normalize to a bullet.
    text = _CID_RE.sub("•", text)
    lines = [ln.rstrip() for ln in text.replace("\r", "").split("\n")]
    # Drop LinkedIn page footers like "Page 1 of 3".
    lines = [ln for ln in lines if not (ln.strip().lower().startswith("page ") and " of " in ln.lower() and len(ln) < 15)]
    return "\n".join(lines).strip()
