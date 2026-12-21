from app.schemas.profile import Identity, StudentProfile
from app.services.background_audit import check_consistency, check_email, check_github, mask_secret, scan_secrets


def test_secret_patterns_detect_and_mask():
    text = "aws = AKIAABCDEFGHIJKLMNOP\ntoken ghp_" + "a" * 36 + "\n-----BEGIN RSA PRIVATE KEY-----"
    hits = scan_secrets(text)
    kinds = {k for k, _ in hits}
    assert {"AWS access key", "GitHub token", "Private key block"} <= kinds
    assert all("AKIAABCDEFGHIJKLMNOP" not in v for _, v in hits)


def test_generic_assignment_ignores_placeholders():
    assert scan_secrets('api_key = "your-api-key-here-please"') == []
    assert scan_secrets('API_KEY="9f8e7d6c5b4a39281706"')


def test_mask():
    assert mask_secret("sk-abcdefghijklmnop").startswith("sk-a") and "abcdefghijk" not in mask_secret("sk-abcdefghijklmnop")


def test_unprofessional_email():
    assert check_email(["partyboy420@gmail.com"])[0]["severity"] == "MEDIUM"
    assert check_email(["jane.doe@mail.uc.edu"]) == []


def test_resume_vs_linkedin_conflicts():
    p = StudentProfile(
        identity=Identity(name="Jane Doe", emails=["jane.doe@mail.uc.edu"]),
        by_source={
            "resume": {"identity": {"name": "Jane Doe"},
                       "experience": [{"org": "Kroger Technology", "title": "Software Engineering Co-op", "start": "Jan 2024", "end": "May 2024"}],
                       "education": [{"gpa": "3.8", "grad_term": "May 2026"}]},
            "linkedin": {"identity": {"name": "Jane Doe"},
                         "experience": [{"org": "Kroger Technology", "title": "Data Analyst Intern", "start": "Jan 2023", "end": "May 2024"}],
                         "education": [{"gpa": "3.5", "grad_term": "May 2026"}]},
        },
        raw_sources={"resume": "x"},
    )
    titles = {f["title"]: f["severity"] for f in check_consistency(p)}
    assert "Job title mismatch at Kroger Technology" in titles
    assert titles["Conflicting start date at Kroger Technology"] == "HIGH"
    assert titles["GPA differs between resume and LinkedIn"] == "HIGH"


def test_github_hygiene():
    gh = {"username": "janedoe", "bio": "", "pinned_source": "graphql", "repos": [
        {"name": "app", "url": "https://github.com/janedoe/app", "readme": "key AKIAABCDEFGHIJKLMNOP", "commit_messages": ["fix this shit"],
         "paths": [".env", "src/main.py", ".env.example"], "size": 10, "pinned": True, "fork": False},
        {"name": "empty", "url": "https://github.com/janedoe/empty", "readme": "", "commit_messages": [], "paths": [], "size": 0,
         "pinned": True, "fork": False},
    ]}
    titles = [f["title"] for f in check_github(gh)]
    assert any("AWS access key" in t for t in titles)
    assert "Sensitive file(s) committed to app" in titles
    assert "Profanity in commit messages in app" in titles
    assert "Pinned repo 'empty' is empty" in titles
