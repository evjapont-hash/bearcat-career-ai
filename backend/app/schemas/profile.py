"""The unified StudentProfile schema every pipeline stage reads from."""

from pydantic import BaseModel, Field


class Identity(BaseModel):
    name: str = ""
    emails: list[str] = Field(default_factory=list)
    phone: str = ""
    location: str = ""
    links: list[str] = Field(default_factory=list)


class Education(BaseModel):
    school: str = ""
    degree: str = ""
    major: str = ""
    gpa: str = ""
    grad_term: str = ""
    start: str = ""
    end: str = ""
    source: str = ""


class Experience(BaseModel):
    id: str = ""
    org: str = ""
    title: str = ""
    location: str = ""
    start: str = ""
    end: str = ""
    bullets: list[str] = Field(default_factory=list)
    source: str = ""


class Project(BaseModel):
    id: str = ""
    name: str = ""
    description: str = ""
    bullets: list[str] = Field(default_factory=list)
    tech: list[str] = Field(default_factory=list)
    url: str = ""
    source: str = ""


class Skills(BaseModel):
    languages: list[str] = Field(default_factory=list)
    frameworks: list[str] = Field(default_factory=list)
    tools: list[str] = Field(default_factory=list)
    other: list[str] = Field(default_factory=list)

    def all(self) -> list[str]:
        seen: dict[str, str] = {}
        for s in [*self.languages, *self.frameworks, *self.tools, *self.other]:
            seen.setdefault(s.lower().strip(), s.strip())
        return [v for v in seen.values() if v]


class GitHubRepo(BaseModel):
    name: str
    description: str = ""
    language: str = ""
    stars: int = 0
    fork: bool = False
    size: int = 0
    url: str = ""
    topics: list[str] = Field(default_factory=list)
    readme_excerpt: str = ""
    pinned: bool = False


class GitHubInfo(BaseModel):
    username: str = ""
    name: str = ""
    bio: str = ""
    url: str = ""
    public_repos: int = 0
    repos: list[GitHubRepo] = Field(default_factory=list)


class PortfolioInfo(BaseModel):
    url: str = ""
    title: str = ""
    text_excerpt: str = ""
    links_ok: list[str] = Field(default_factory=list)
    links_broken: list[str] = Field(default_factory=list)
    reachable: bool = True


class HandshakeInfo(BaseModel):
    saved_jobs: list[str] = Field(default_factory=list)
    interests: list[str] = Field(default_factory=list)


class StudentProfile(BaseModel):
    identity: Identity = Field(default_factory=Identity)
    summary: str = ""
    education: list[Education] = Field(default_factory=list)
    experience: list[Experience] = Field(default_factory=list)
    projects: list[Project] = Field(default_factory=list)
    skills: Skills = Field(default_factory=Skills)
    certifications: list[str] = Field(default_factory=list)
    github: GitHubInfo | None = None
    portfolio: PortfolioInfo | None = None
    handshake: HandshakeInfo | None = None
    # Per-source extracted plaintext — retained so the consistency audit and the
    # resume-tailoring guardrail can check claims against original evidence.
    raw_sources: dict[str, str] = Field(default_factory=dict)
    # Per-source structured parses (resume / linkedin), kept for cross-checking.
    by_source: dict[str, dict] = Field(default_factory=dict)


class Preferences(BaseModel):
    free_text: str = ""
    target_roles: list[str] = Field(default_factory=list)
    industry: str = ""
    job_type: str = "either"  # internship | co-op | either
    locations: list[str] = Field(default_factory=list)
    remote_ok: bool = True
    grad_term: str = ""
