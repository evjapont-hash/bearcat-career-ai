import asyncio

from app.schemas.profile import Experience, Identity, Skills, StudentProfile
from app.services.resume_tailor import check_bullet, tailor


def test_rephrase_is_allowed():
    ok, _ = check_bullet("Built a Flask API for course scheduling used by 200 students",
                         "Developed a Flask API for course scheduling serving 200 students", set())
    assert ok
    # Even a plausible-sounding addition ("REST") is not in the source, so it is rejected.
    assert not check_bullet("Built a Flask API", "Built a Flask REST API", set())[0]


def test_new_metric_is_rejected():
    ok, reason = check_bullet("Built a Flask API for course scheduling", "Built a Flask API that cut latency by 40%", set())
    assert not ok and "numbers" in reason


def test_new_skill_is_rejected():
    ok, reason = check_bullet("Built a Flask API for course scheduling", "Built a Flask API on Kubernetes with Docker", set())
    assert not ok and "skills" in reason


def test_heuristic_tailor_only_uses_source_bullets():
    p = StudentProfile(
        identity=Identity(name="Jane Doe", emails=["jane@mail.uc.edu"]),
        experience=[Experience(id="e1", org="Acme", title="SWE Co-op", bullets=["Wrote Python ETL jobs", "Ran team meetings"])],
        skills=Skills(languages=["Python"]),
    )
    content = asyncio.run(tailor(p, {"id": 1, "title": "Data Engineering Intern", "company": "X",
                                     "description": "Python ETL pipelines, SQL, Airflow"}))
    bullets = [b["text"] for x in content["experience"] for b in x["bullets"]]
    assert bullets[0] == "Wrote Python ETL jobs"  # most relevant first
    assert set(bullets) <= {"Wrote Python ETL jobs", "Ran team meetings"}
    assert all(b["source_ref"]["id"] == "e1" for x in content["experience"] for b in x["bullets"])
