"""Date-range helpers shared by the parsers and the consistency audit."""

import re

MONTHS = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
    "jul": 7, "aug": 8, "sep": 9, "sept": 9, "oct": 10, "nov": 11, "dec": 12,
}
SEASONS = {"spring": 3, "summer": 6, "fall": 9, "autumn": 9, "winter": 12}

_MONTH_RE = r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?|spring|summer|fall|autumn|winter)"
_POINT_RE = rf"(?:{_MONTH_RE}\.?\s+\d{{4}}|\d{{1,2}}/\d{{4}}|\d{{4}})"
DATE_RANGE_RE = re.compile(
    rf"(?P<start>{_POINT_RE})\s*(?:-|–|—|to)\s*(?P<end>{_POINT_RE}|present|current|now)",
    re.I,
)
SINGLE_DATE_RE = re.compile(rf"(?:expected\s+)?(?P<d>{_MONTH_RE}\.?\s+\d{{4}})", re.I)


def parse_point(s: str) -> tuple[int, int] | None:
    """'Aug 2023' -> (2023, 8); '2023' -> (2023, 0); 'present' -> None."""
    s = s.strip().lower().rstrip(".")
    if s in ("present", "current", "now", ""):
        return None
    m = re.match(r"(\d{1,2})/(\d{4})", s)
    if m:
        return int(m.group(2)), int(m.group(1))
    m = re.match(r"([a-z]+)\.?\s+(\d{4})", s)
    if m:
        key = m.group(1)[:4] if m.group(1).startswith("sept") else m.group(1)[:3]
        month = MONTHS.get(key) or SEASONS.get(m.group(1), 0)
        return int(m.group(2)), month
    m = re.match(r"(\d{4})", s)
    if m:
        return int(m.group(1)), 0
    return None


def find_range(text: str) -> tuple[str, str, str] | None:
    """Return (start, end, matched_text) for the first date range in text."""
    m = DATE_RANGE_RE.search(text)
    if not m:
        return None
    return m.group("start"), m.group("end"), m.group(0)


def months_apart(a: str, b: str) -> int | None:
    pa, pb = parse_point(a), parse_point(b)
    if not pa or not pb:
        return None
    if pa[1] == 0 or pb[1] == 0:
        return abs(pa[0] - pb[0]) * 12
    return abs((pa[0] * 12 + pa[1]) - (pb[0] * 12 + pb[1]))
