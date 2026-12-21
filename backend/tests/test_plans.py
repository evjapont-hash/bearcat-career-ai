from datetime import datetime, timezone

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.main import app
from app.models import User
from app.services.plans import require_feature, require_quota, roll_usage_period


def test_free_resume_quota_raises_402_with_upgrade_payload():
    u = User(email="a@b.c", name="A", plan="free", resumes_generated=2, usage_period=datetime.now(timezone.utc).strftime("%Y-%m"))
    with pytest.raises(HTTPException) as ei:
        require_quota(u, "resumes_per_month")
    assert ei.value.status_code == 402
    d = ei.value.detail
    assert d["error"] == "upgrade_required" and d["limit"] == 2 and d["used"] == 2 and d["upgrade_url"] == "/pricing"


def test_pro_is_unlimited():
    u = User(email="a@b.c", name="A", plan="pro", resumes_generated=500, usage_period=datetime.now(timezone.utc).strftime("%Y-%m"))
    require_quota(u, "resumes_per_month")  # no raise


def test_monthly_reset():
    u = User(email="a@b.c", name="A", plan="free", resumes_generated=2, runs_this_month=9, usage_period="2020-01")
    roll_usage_period(u)
    assert u.resumes_generated == 0 and u.runs_this_month == 0
    require_quota(u, "resumes_per_month")


def test_pro_only_feature_is_403_on_free():
    with pytest.raises(HTTPException) as ei:
        require_feature(User(email="x@y.z", name="x", plan="free"), "advisor_csv_export")
    assert ei.value.status_code == 403 and ei.value.detail["feature"] == "advisor_csv_export"


def test_api_flow_dev_toggle_and_csv_gate():
    with TestClient(app) as c:
        adv = c.post("/api/auth/login", json={"email": "adv@uc.edu", "role": "advisor", "name": "Advisor"}).json()
        h = {"X-User-Id": str(adv["id"])}
        r = c.get("/api/advisor/export.csv", headers=h)
        assert r.status_code == 403 and r.json()["detail"]["error"] == "upgrade_required"
        assert c.post("/api/dev/plan", json={"plan": "pro"}, headers=h).json()["plan"] == "pro"
        r = c.get("/api/advisor/export.csv", headers=h)
        assert r.status_code == 200 and r.text.startswith("student_id")


def test_free_advisor_sees_at_most_five_students():
    with TestClient(app) as c:
        adv = c.post("/api/auth/login", json={"email": "adv2@uc.edu", "role": "advisor"}).json()
        ids = [c.post("/api/auth/login", json={"email": f"s{i}@mail.uc.edu", "role": "student"}).json()["id"] for i in range(8)]
        h = {"X-User-Id": str(adv["id"])}
        data = c.get("/api/advisor/students", headers=h).json()
        assert len(data["students"]) == 5 and data["hidden"] >= 3
        hidden_id = ids[-1]
        r = c.get(f"/api/students/data?student_id={hidden_id}", headers=h)
        assert r.status_code == 402
