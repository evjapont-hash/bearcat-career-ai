"""Deterministic resume / LinkedIn-PDF parsers.

Used directly when no LLM is configured, and as the trusted baseline for the
consistency audit (which compares the two sources) even when one is.
"""

import re

from ...data.wordlists import SKILL_VOCAB
from .dates import SINGLE_DATE_RE, find_range

DATE_CUT_RE = re.compile(r"\s+(?=(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec|spring|summer|fall|winter)[a-z]*\.?\s+\d{4})", re.I)

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
PHONE_RE = re.compile(r"(?:\+?1[\s.\-]?)?\(?\d{3}\)?[\s.\-]?\d{3}[\s.\-]?\d{4}")
URL_RE = re.compile(r"(?:https?://)?(?:www\.)?(?:linkedin\.com/in/[\w\-%]+|github\.com/[\w\-]+|[\w\-]+\.(?:dev|io|me|com|net|org|app)(?:/[\w\-./]*)?)", re.I)
GPA_RE = re.compile(r"\bGPA[:\s]*([0-4]\.\d{1,2})|([0-4]\.\d{1,2})\s*/\s*4\.0{1,2}", re.I)
BULLET_RE = re.compile(r"^\s*(?:[•●▪◦‣∙·*\-–]|•||o\s)\s*")

SECTION_ALIASES = {
    "education": ["education", "academic background", "academics"],
    "experience": [
        "experience", "work experience", "professional experience", "employment", "work history",
        "relevant experience", "co-op experience", "internship experience", "leadership experience",
    ],
    "projects": ["projects", "academic projects", "personal projects", "technical projects", "selected projects"],
    "skills": ["skills", "technical skills", "top skills", "skills & interests", "skills and interests", "technologies"],
    "certifications": ["certifications", "certificates", "licenses & certifications", "licenses and certifications"],
    "summary": ["summary", "profile", "about", "objective", "professional summary"],
    "awards": ["honors", "awards", "honors & awards", "honors-awards", "activities", "involvement", "leadership"],
    "contact": ["contact"],
    "languages_spoken": ["languages"],
}


def _section_of(line: str) -> str | None:
    s = re.sub(r"[^a-z&\- ]", "", line.strip().lower()).strip()
    if not s or len(s) > 40:
        return None
    for key, aliases in SECTION_ALIASES.items():
        if s in aliases:
            return key
    return None


def split_sections(text: str) -> dict[str, list[str]]:
    sections: dict[str, list[str]] = {"header": []}
    current = "header"
    for raw in text.split("\n"):
        line = raw.strip()
        if not line or line == "=== MAIN ===":
            continue
        sec = _section_of(line)
        if sec:
            current = sec
            sections.setdefault(current, [])
            continue
        sections.setdefault(current, []).append(line)
    return sections


def extract_skills(text: str) -> dict[str, list[str]]:
    found: dict[str, list[str]] = {k: [] for k in SKILL_VOCAB}
    for group, skills in SKILL_VOCAB.items():
        for skill in skills:
            pat = r"(?<![\w+#.])" + re.escape(skill) + r"(?![\w+#])"
            flags = 0 if len(skill) <= 2 else re.I  # "C", "R", "Go" must match case exactly
            if re.search(pat, text, flags):
                found[group].append(skill)
    # Avoid "Go" false positives from prose ("go to market").
    if "Go" in found["languages"] and not re.search(r"\bGo(lang)?\b(?!\s+to\b)", text):
        found["languages"].remove("Go")
    return found


def _split_title_org(header: str) -> tuple[str, str]:
    for sep in (" | ", " — ", " – ", " - ", " at ", ", "):
        if sep in header:
            a, b = header.split(sep, 1)
            return a.strip(), b.strip()
    return header.strip(), ""


def _parse_entries(lines: list[str], kind: str) -> list[dict]:
    """Group lines into entries; a line containing a date range starts/annotates an entry."""
    entries: list[dict] = []
    cur: dict | None = None
    pending_header: list[str] = []
    for line in lines:
        is_bullet = bool(BULLET_RE.match(line))
        rng = find_range(line)
        if rng and not is_bullet:
            start, end, matched = rng
            head = line.replace(matched, "").strip(" |,–—-()\t")
            header_lines = [h for h in [*pending_header, head] if h]
            cur = {"start": start, "end": end, "header_lines": header_lines, "bullets": [], "desc": []}
            entries.append(cur)
            pending_header = []
            continue
        if is_bullet:
            if cur is None:
                cur = {"start": "", "end": "", "header_lines": pending_header, "bullets": [], "desc": []}
                entries.append(cur)
                pending_header = []
            cur["bullets"].append(BULLET_RE.sub("", line).strip())
            continue
        # Non-bullet, non-date line: either a continuation, an org/location line, or the next header.
        if cur is not None and cur["bullets"] and line[:1].islower():
            cur["bullets"][-1] += " " + line
        elif cur is not None and not cur["bullets"] and len(cur["header_lines"]) < 3 and len(line) < 90:
            cur["header_lines"].append(line)
        elif cur is not None and cur["bullets"] is not None and len(line) > 90:
            cur["desc"].append(line)
        else:
            pending_header.append(line)
            if len(pending_header) > 3:
                pending_header = pending_header[-3:]
    out = []
    for i, e in enumerate(entries):
        hl = [h for h in e["header_lines"] if h]
        bullets = e["bullets"] or e["desc"]
        if kind == "experience":
            title, org = "", ""
            if len(hl) >= 2:
                a, b = hl[0], hl[1]
                t1, o1 = _split_title_org(a)
                if o1:
                    title, org = t1, o1
                else:
                    # Resume convention is usually "Org\nTitle" or "Title\nOrg" — pick by keyword.
                    if re.search(r"intern|engineer|developer|analyst|assistant|manager|co-?op|associate|lead|specialist|researcher|consultant|tutor|technician", a, re.I):
                        title, org = a, b
                    else:
                        org, title = a, b
            elif hl:
                title, org = _split_title_org(hl[0])
            out.append({
                "id": f"exp{i}", "title": title, "org": org, "start": e["start"], "end": e["end"],
                "bullets": bullets,
            })
        else:
            name = hl[0] if hl else (bullets[0][:60] if bullets else f"Project {i + 1}")
            name, _ = _split_title_org(name)
            out.append({
                "id": f"proj{i}", "name": name, "description": " ".join(hl[1:]),
                "bullets": bullets, "tech": [s for g in extract_skills(" ".join(hl + bullets)).values() for s in g],
            })
    return out


def _parse_education(lines: list[str]) -> list[dict]:
    blob = "\n".join(lines)
    out: list[dict] = []
    chunks: list[list[str]] = []
    for line in lines:
        if re.search(r"university|college|institute|school", line, re.I) and not BULLET_RE.match(line):
            chunks.append([line])
        elif chunks:
            chunks[-1].append(line)
    if not chunks and lines:
        chunks = [lines]
    for chunk in chunks:
        text = " ".join(chunk)
        school = re.split(r"\s[|·–—-]\s|,\s(?=[A-Z][a-z]+,? [A-Z]{2}\b)", chunk[0])[0].strip()
        deg = re.search(r"\b(Bachelor|Master|B\.S\.?|B\.A\.?|M\.S\.?|BS|BA|MS|BSc|MSc|Associate|Ph\.?D\.?)\b[^,|\n·]*", text)
        gpa = GPA_RE.search(text)
        rng = find_range(text)
        single = SINGLE_DATE_RE.findall(text)
        grad = rng[1] if rng else (single[-1] if single else "")
        major, degree = "", ""
        if deg:
            # Cut the degree at GPA / dates / separators that often share the line.
            degree = re.split(r"\s+(?:GPA|Cumulative|Expected|Anticipated)\b|\s{2,}|\s[-–—|]\s", deg.group(0))[0]
            degree = (DATE_CUT_RE.split(degree)[0]).strip(" ,;")
            m = re.search(r"\bin\s+([A-Z][\w&/ ]+)$", degree) or re.search(r"\b(?:in|of)\s+([A-Z][\w&/ ]+)$", degree)
            major = m.group(1).strip() if m else ""
            if major.lower().startswith(("science in ", "arts in ")):
                major = major.split(" in ", 1)[1]
        out.append({
            "school": school, "degree": degree, "major": major,
            "gpa": (gpa.group(1) or gpa.group(2)) if gpa else "",
            "start": rng[0] if rng else "", "end": grad, "grad_term": grad,
        })
    if not out and GPA_RE.search(blob):
        g = GPA_RE.search(blob)
        out.append({"school": "", "gpa": g.group(1) or g.group(2)})
    return out


def parse_resume_text(text: str, source: str = "resume") -> dict:
    sec = split_sections(text)
    header = sec.get("header", [])
    name = ""
    for line in header[:4]:
        if not EMAIL_RE.search(line) and not PHONE_RE.search(line) and 2 <= len(line.split()) <= 4 and not any(c.isdigit() for c in line):
            name = line.title() if line.isupper() else line
            break
    emails = sorted(set(EMAIL_RE.findall(text)))
    phone_m = PHONE_RE.search("\n".join(header[:8]) or text)
    links = sorted({u if u.startswith("http") else f"https://{u}" for u in URL_RE.findall("\n".join(header[:10]))
                    if not EMAIL_RE.search(u) and "@" not in u})
    skills_text = "\n".join(sec.get("skills", [])) or text
    skills = extract_skills(skills_text)
    return {
        "identity": {"name": name, "emails": emails, "phone": phone_m.group(0) if phone_m else "", "links": links},
        "summary": " ".join(sec.get("summary", []))[:1200],
        "education": _parse_education(sec.get("education", [])),
        "experience": [{**e, "source": source} for e in _parse_entries(sec.get("experience", []), "experience")],
        "projects": [{**p, "source": source} for p in _parse_entries(sec.get("projects", []), "projects")],
        "skills": skills,
        "certifications": [BULLET_RE.sub("", c) for c in sec.get("certifications", [])][:15],
    }


def parse_linkedin_text(text: str) -> dict:
    """LinkedIn 'Save to PDF' layout: sidebar (Contact/Top Skills/...) then name, headline,
    Summary, Experience (Company / Title / dates (duration) / location / description), Education."""
    sidebar, _, main = text.partition("=== MAIN ===")
    if not main:
        main, sidebar = text, ""
    side_sec = split_sections(sidebar)
    main_sec = split_sections(main)
    header = main_sec.get("header", [])
    name = header[0] if header else ""
    headline = header[1] if len(header) > 1 else ""

    exp_lines = main_sec.get("experience", [])
    experience: list[dict] = []
    date_idx = [i for i, ln in enumerate(exp_lines) if find_range(ln)]
    duration_re = re.compile(r"\d+\s+(years?|months?)(\s+\d+\s+months?)?")
    for n, i in enumerate(date_idx):
        rng = find_range(exp_lines[i])
        title = exp_lines[i - 1] if i >= 1 else ""
        org = exp_lines[i - 2] if i >= 2 else ""
        # Multi-role companies: "Company\n2 years\nTitle\nDates" — skip duration-only lines.
        if org and duration_re.fullmatch(org.strip()):
            org = exp_lines[i - 3] if i >= 3 else ""
        if org and n > 0 and i - 2 <= date_idx[n - 1]:
            org = experience[-1]["org"] if experience else org  # another role at the same company
        nxt = date_idx[n + 1] if n + 1 < len(date_idx) else len(exp_lines) + 2
        j = i + 1
        if j < len(exp_lines) and len(exp_lines[j]) < 60 and "," in exp_lines[j]:
            j += 1  # location line
        desc = [BULLET_RE.sub("", ln) for ln in exp_lines[j : max(j, nxt - 2)]]
        experience.append({
            "id": f"li{i}", "title": title, "org": org, "start": rng[0], "end": rng[1],
            "bullets": [d for d in desc if d], "source": "linkedin",
        })

    edu_lines = main_sec.get("education", [])
    education = []
    k = 0
    while k < len(edu_lines):
        school = edu_lines[k]
        detail = edu_lines[k + 1] if k + 1 < len(edu_lines) else ""
        rng = find_range(detail) or find_range(school)
        deg = detail.split("·")[0].strip() if "·" in detail else detail
        gpa = GPA_RE.search(detail)
        education.append({
            "school": school, "degree": deg, "start": rng[0] if rng else "", "end": rng[1] if rng else "",
            "grad_term": rng[1] if rng else "", "gpa": (gpa.group(1) or gpa.group(2)) if gpa else "",
            "source": "linkedin",
        })
        k += 2

    skills_lines = side_sec.get("skills", []) + main_sec.get("skills", [])
    skills = extract_skills("\n".join(skills_lines) + "\n" + main)
    skills["other"] = sorted(set(skills["other"]) | {s for s in skills_lines if len(s) < 40})
    contact = "\n".join(side_sec.get("contact", []) + side_sec.get("header", []))
    return {
        "identity": {
            "name": name,
            "emails": sorted(set(EMAIL_RE.findall(contact or text))),
            "links": sorted({f"https://{u}" if not u.startswith("http") else u for u in URL_RE.findall(contact)}),
        },
        "summary": " ".join(main_sec.get("summary", []))[:1500] or headline,
        "headline": headline,
        "education": education,
        "experience": experience,
        "projects": [],
        "skills": skills,
        "certifications": side_sec.get("certifications", [])[:15],
    }


def parse_handshake_text(text: str) -> dict:
    """Pasted Handshake profile / saved jobs: pull skills, interests and job titles."""
    lines = [ln.strip() for ln in text.split("\n") if ln.strip()]
    saved = [ln for ln in lines if re.search(r"intern|co-?op|analyst|engineer|developer|associate", ln, re.I) and len(ln) < 120][:30]
    sec = split_sections(text)
    interests = sec.get("awards", [])[:10]
    return {"saved_jobs": saved, "interests": interests, "skills": extract_skills(text)}
