from app.services.job_search import is_student_role, parse_ashby, parse_greenhouse, parse_lever, parse_serpapi
from app.services.networking import LINKEDIN_LIMIT, parse_linkedin_result, template_message, trim_message
from app.services.parsers.heuristic import parse_resume_text
from app.schemas.profile import Identity, Project, StudentProfile

GREENHOUSE = {"jobs": [{"id": 1, "title": "Software Engineering Intern", "location": {"name": "Remote - US"},
                        "absolute_url": "https://boards.greenhouse.io/x/jobs/1", "content": "&lt;p&gt;Python &amp;amp; SQL&lt;/p&gt;",
                        "updated_at": "2026-11-01"}]}
LEVER = [{"id": "abc", "text": "Data Co-op", "categories": {"location": "Cincinnati, OH"}, "hostedUrl": "https://jobs.lever.co/x/abc",
          "descriptionPlain": "Use Python", "lists": [{"text": "Requirements", "content": "<li>SQL</li>"}], "createdAt": 1}]
ASHBY = {"jobs": [{"id": "z", "title": "ML Intern", "location": "NYC", "jobUrl": "https://jobs.ashbyhq.com/x/z",
                   "descriptionPlain": "PyTorch", "isListed": True, "isRemote": False, "publishedAt": "2026-10-10"}]}
SERP = {"jobs_results": [{"job_id": "j1", "title": "Finance Intern", "company_name": "P&G", "location": "Cincinnati, OH",
                          "description": "Excel", "apply_options": [{"link": "https://pg.com/apply"}],
                          "detected_extensions": {"posted_at": "3 days ago"}}]}


def test_ats_parsers():
    g = parse_greenhouse(GREENHOUSE, "X")[0]
    assert g["title"] == "Software Engineering Intern" and "Python & SQL" in g["description"] and g["remote"]
    l = parse_lever(LEVER, "X")[0]
    assert l["location"] == "Cincinnati, OH" and "SQL" in l["description"]
    a = parse_ashby(ASHBY, "X")[0]
    assert a["url"].endswith("/z")
    s = parse_serpapi(SERP)[0]
    assert s["company"] == "P&G" and s["url"] == "https://pg.com/apply"


def test_student_role_filter():
    assert is_student_role("Software Engineering Intern", "either")
    assert is_student_role("Co-op, Data Science", "co-op")
    assert not is_student_role("Senior Staff Engineer", "either")


def test_linkedin_xray_parse():
    p = parse_linkedin_result("Jane Doe - University Recruiter - Kroger | LinkedIn", "https://www.linkedin.com/in/janedoe?trk=x",
                              "University of Cincinnati alum, recruiting at Kroger", "Kroger")
    assert p["name"] == "Jane Doe" and p["linkedin_url"] == "https://www.linkedin.com/in/janedoe"
    assert parse_linkedin_result("Kroger Jobs - Hiring now | LinkedIn", "https://www.linkedin.com/in/x", "", "Kroger") is None
    assert parse_linkedin_result("Jane Doe - Engineer - Acme | LinkedIn", "https://example.com/janedoe", "", "Acme") is None


def test_messages_under_limit():
    assert len(trim_message("word " * 200)) <= LINKEDIN_LIMIT
    prof = StudentProfile(identity=Identity(name="Sam Lee"), projects=[Project(name="Bearcat Bus Tracker")])
    msg = template_message({"name": "Jane Doe", "contact_type": "uc_alumni"}, "Kroger", "Data Intern", prof)
    assert len(msg) <= LINKEDIN_LIMIT and "Bearcat" in msg and "Jane" in msg


def test_resume_text_parse():
    text = """JANE DOE
jane.doe@mail.uc.edu | (513) 555-0100 | github.com/janedoe
EDUCATION
University of Cincinnati, Cincinnati, OH
Bachelor of Science in Computer Science  GPA: 3.72   Aug 2022 - May 2026
EXPERIENCE
Software Engineering Co-op | Kroger Technology   Jan 2024 - May 2024
• Built Python ETL pipelines in Airflow
• Wrote SQL dashboards in Tableau
PROJECTS
Bearcat Bus Tracker   Sep 2023 - Dec 2023
• React app showing live shuttle locations
SKILLS
Python, SQL, React, Docker, Git
"""
    r = parse_resume_text(text)
    assert r["identity"]["name"] == "Jane Doe"
    assert r["education"][0]["gpa"] == "3.72"
    exp = r["experience"][0]
    assert exp["org"] == "Kroger Technology" and exp["title"] == "Software Engineering Co-op" and len(exp["bullets"]) == 2
    assert "Python" in r["skills"]["languages"] and "React" in r["skills"]["frameworks"]
    assert r["projects"][0]["name"] == "Bearcat Bus Tracker"
