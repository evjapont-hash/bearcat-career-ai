"""Tailored Resume Generator with a strict no-fabrication guardrail.

Every output bullet must trace back (source_ref) to a bullet in the student's
master profile. Rewrites may rephrase and emphasize JD keywords, but may NOT
introduce numbers/metrics or skills that the source bullet / profile lacks —
any rewrite that does is replaced by the original bullet.
"""

import asyncio
import re
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

from ..config import RESUME_DIR
from ..data.wordlists import ALL_SKILLS
from ..schemas.profile import StudentProfile
from .llm import dumps, get_llm
from .parsers.heuristic import extract_skills
from .pdf_render import render_first_fitting

TEMPLATES = Environment(
    loader=FileSystemLoader(Path(__file__).resolve().parent.parent / "templates"),
    autoescape=select_autoescape(["html"]),
)
NUM_RE = re.compile(r"\$?\d[\d,]*(?:\.\d+)?\s*(?:%|k|m|x|\+)?", re.I)
STOP = set("the a an and or of to in for with on at by from as is are be this that we you our your will using use".split())


# ── Guardrail ───────────────────────────────────────────────────────────────
def _numbers(s: str) -> set[str]:
    return {re.sub(r"[\s,$]", "", n).lower().rstrip("+") for n in NUM_RE.findall(s) if re.search(r"\d", n)}


def _skills_in(s: str) -> set[str]:
    return {x.lower() for g in extract_skills(s).values() for x in g}


def check_bullet(original: str, rewritten: str, allowed_skills: set[str]) -> tuple[bool, str]:
    """Return (ok, reason). Allowed = rephrasing; forbidden = new metrics or new skills."""
    rewritten = rewritten.strip()
    if not rewritten:
        return False, "empty"
    new_nums = _numbers(rewritten) - _numbers(original)
    if new_nums:
        return False, f"introduces numbers not in source: {sorted(new_nums)}"
    new_skills = _skills_in(rewritten) - _skills_in(original) - allowed_skills
    if new_skills:
        return False, f"introduces skills not in profile: {sorted(new_skills)}"
    if len(rewritten) > max(260, int(len(original) * 1.6)):
        return False, "rewrite is much longer than source"
    return True, ""


def check_free_text(text: str, profile_corpus: str, allowed_skills: set[str]) -> bool:
    return not (_numbers(text) - _numbers(profile_corpus)) and not (_skills_in(text) - allowed_skills)


# ── Relevance ───────────────────────────────────────────────────────────────
def _keywords(text: str) -> set[str]:
    words = {w for w in re.findall(r"[a-z][a-z+#.\-]{2,}", text.lower()) if w not in STOP}
    return words | _skills_in(text)


def _relevance(text: str, jd_kw: set[str]) -> float:
    """JD skill hits dominate; general keyword overlap breaks ties."""
    kw = _keywords(text)
    skill_hits = len(_skills_in(text) & jd_kw)
    return 3 * skill_hits + len(kw & jd_kw) / (1 + len(kw) ** 0.3)


def _item_weight(item: dict) -> float:
    """Resume/LinkedIn items outrank GitHub-only repos; trivial repos sink."""
    o = item["obj"]
    if getattr(o, "source", "") != "github":
        return 1.0
    text = " ".join(item["bullets"]) + getattr(o, "description", "")
    return 0.6 if len(text) >= 60 else 0.2


def _when(start: str, end: str) -> str:
    return f"{start} – {end}" if start and end else (end or start or "")


def build_master(profile: StudentProfile) -> dict:
    """Flatten the profile into addressable items: {id: {kind, title, bullets[]...}}."""
    items = {}
    for e in profile.experience:
        if e.bullets or e.title:
            items[e.id or f"exp{len(items)}"] = {"kind": "experience", "obj": e, "bullets": list(e.bullets)}
    for p in profile.projects:
        bl = list(p.bullets) or ([p.description] if p.description else [])
        items[p.id or f"proj{len(items)}"] = {"kind": "project", "obj": p, "bullets": bl}
    return items


TAILOR_SYSTEM = """You tailor a student's resume to one job description.
ABSOLUTE RULES (violations are discarded automatically):
- Only rephrase existing bullets. Each output bullet MUST cite source_ref {"id": item id, "index": bullet index}.
- Never add numbers, metrics, percentages, tools, languages or skills that are not in that same item. Never invent responsibilities, employers or outcomes.
- You may: reorder, tighten wording, lead with a strong verb, and surface JD keywords the bullet genuinely supports.
- Choose the most relevant items/bullets; at most 4 bullets per item.
Return JSON: {"summary": "1-2 sentence summary using only facts from the profile",
"items":[{"id":str,"bullets":[{"source_ref":{"id":str,"index":int},"text":str}]}],
"skills_priority":[str]}"""


async def tailor(profile: StudentProfile, job: dict) -> dict:
    jd = f"{job['title']} {job['description']}"
    jd_kw = _keywords(jd)
    jd_skills = _skills_in(jd)
    allowed = {s.lower() for s in profile.skills.all()}
    master = build_master(profile)
    corpus = " ".join([*profile.raw_sources.values(), profile.summary])

    # Rank items and bullets by JD relevance (works with or without an LLM).
    def item_score(k: str) -> float:
        o = master[k]["obj"]
        text = " ".join([*master[k]["bullets"], getattr(o, "title", "") or getattr(o, "name", ""), *getattr(o, "tech", [])])
        return (1 + _relevance(text, jd_kw)) * _item_weight(master[k])

    ranked_ids = sorted(master, key=item_score, reverse=True)
    chosen: dict[str, list[dict]] = {}
    for k in ranked_ids:
        bl = master[k]["bullets"]
        order = sorted(range(len(bl)), key=lambda i: _relevance(bl[i], jd_kw), reverse=True)[:4]
        chosen[k] = [{"source_ref": {"id": k, "index": i}, "text": bl[i], "rewritten": False} for i in order]

    summary = ""
    skills_priority: list[str] = []
    rejected: list[dict] = []
    method = "heuristic"
    llm = get_llm()
    if llm.available and master:
        payload = {
            "job": {"title": job["title"], "company": job["company"], "description": job["description"][:6000]},
            "student_skills": profile.skills.all(),
            "education": [e.model_dump(exclude={"source"}) for e in profile.education][:2],
            "items": [{"id": k, "kind": v["kind"], "title": getattr(v["obj"], "title", "") or getattr(v["obj"], "name", ""),
                       "org": getattr(v["obj"], "org", ""), "bullets": list(enumerate(v["bullets"]))}
                      for k, v in master.items()],
        }
        try:
            data = await llm.complete_json(TAILOR_SYSTEM, dumps(payload), max_tokens=5000)
            method = llm.name
            for item in data.get("items", []):
                iid = item.get("id")
                if iid not in master:
                    continue
                out = []
                for b in item.get("bullets", [])[:4]:
                    ref = b.get("source_ref") or {}
                    idx = ref.get("index")
                    if ref.get("id") != iid or not isinstance(idx, int) or not (0 <= idx < len(master[iid]["bullets"])):
                        rejected.append({"text": b.get("text", ""), "reason": "missing/invalid source_ref"})
                        continue
                    original = master[iid]["bullets"][idx]
                    # A rewrite may only name skills evidenced by THIS item (its bullets, tech, title) —
                    # not skills the student used elsewhere.
                    o = master[iid]["obj"]
                    item_text = " ".join([*master[iid]["bullets"], *getattr(o, "tech", []), getattr(o, "title", ""),
                                          getattr(o, "name", ""), getattr(o, "description", "")])
                    ok, reason = check_bullet(original, b.get("text", ""), _skills_in(item_text))
                    if ok:
                        out.append({"source_ref": {"id": iid, "index": idx}, "text": b["text"].strip(), "rewritten": True})
                    else:
                        rejected.append({"text": b.get("text", ""), "reason": reason, "kept_original": original})
                        out.append({"source_ref": {"id": iid, "index": idx}, "text": original, "rewritten": False})
                if out:
                    chosen[iid] = out
            llm_order = [i.get("id") for i in data.get("items", []) if i.get("id") in master]
            ranked_ids = llm_order + [k for k in ranked_ids if k not in llm_order]
            s = (data.get("summary") or "").strip()
            if s and check_free_text(s, corpus, allowed):
                summary = s
            elif s:
                rejected.append({"text": s, "reason": "summary contained unsupported claims"})
            skills_priority = [x for x in data.get("skills_priority", []) if x.lower() in allowed]
        except Exception as e:
            rejected.append({"text": "", "reason": f"LLM tailoring failed, used reorder-only mode: {e}"})

    # Skills: profile skills only, JD-relevant first.
    sk = profile.skills
    def order(xs: list[str]) -> list[str]:
        pri = {s.lower(): i for i, s in enumerate(skills_priority)}
        return sorted(xs, key=lambda s: (s.lower() not in jd_skills, pri.get(s.lower(), 99)))
    skills_rows = [(label, order(xs)[:14]) for label, xs in
                   (("Languages", sk.languages), ("Frameworks & Libraries", sk.frameworks), ("Tools & Platforms", sk.tools), ("Other", sk.other)) if xs]

    exp_ids = [k for k in ranked_ids if master[k]["kind"] == "experience"]
    proj_ids = [k for k in ranked_ids if master[k]["kind"] == "project"]
    # Keep experience chronological-ish (as listed), projects by relevance.
    exp_ids = sorted(exp_ids[:4], key=lambda k: list(master).index(k))
    content = {
        "job": {"id": job.get("id"), "title": job["title"], "company": job["company"]},
        "method": method,
        "name": profile.identity.name or "Your Name",
        "contact": [x for x in [profile.identity.location, profile.identity.phone, *(profile.identity.emails[:1]),
                                *[l.replace("https://", "").replace("www.", "") for l in profile.identity.links[:3]]] if x],
        "summary": summary,
        "education": [{"school": e.school, "degree": e.degree, "major": e.major, "gpa": e.gpa, "when": e.grad_term or _when(e.start, e.end)}
                      for e in profile.education[:2]],
        "skills": skills_rows,
        "experience": [{"id": k, "title": master[k]["obj"].title, "org": master[k]["obj"].org, "location": master[k]["obj"].location,
                        "when": _when(master[k]["obj"].start, master[k]["obj"].end), "bullets": chosen[k]} for k in exp_ids],
        "projects": [{"id": k, "name": master[k]["obj"].name, "tech": master[k]["obj"].tech[:5], "description": master[k]["obj"].description,
                      "bullets": chosen[k]} for k in proj_ids[:3]],
        "certifications": profile.certifications[:6],
        "guardrail": {"rejected": rejected, "rewritten": sum(1 for v in chosen.values() for b in v if b["rewritten"])},
    }
    return content


def _variants(content: dict) -> list[str]:
    tpl = TEMPLATES.get_template("resume.html")
    out = []
    plans = [(10.5, 7, 4, 3), (10, 6, 4, 3), (9.5, 5, 3, 3), (9.5, 5, 3, 2), (9, 4, 3, 2), (9, 4, 2, 1)]
    for font, gap, max_b, max_p in plans:
        r = {**content,
             "experience": [{**x, "bullets": [b["text"] for b in x["bullets"][:max_b]]} for x in content["experience"]],
             "projects": [{**p, "bullets": [b["text"] for b in p["bullets"][:max(1, max_b - 1)]]} for p in content["projects"][:max_p]]}
        out.append(tpl.render(r=r, font=font, gap=gap))
    return out


async def render_pdf(content: dict, filename: str) -> tuple[Path, dict]:
    out = RESUME_DIR / filename
    info = await asyncio.to_thread(render_first_fitting, _variants(content), out)
    return out, info


__all__ = ["tailor", "render_pdf", "check_bullet", "ALL_SKILLS"]
