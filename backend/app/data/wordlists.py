"""Vocabularies used by heuristic parsing, scoring and auditing."""

# Canonical skill names (case-insensitive match on word boundaries). Grouped for the profile.
SKILL_VOCAB: dict[str, list[str]] = {
    "languages": [
        "Python", "Java", "JavaScript", "TypeScript", "C", "C++", "C#", "Go", "Rust", "Kotlin", "Swift",
        "Ruby", "PHP", "R", "MATLAB", "SQL", "Scala", "Bash", "PowerShell", "HTML", "CSS", "Dart",
        "Julia", "Verilog", "VHDL", "Assembly", "Lua", "Perl", "Haskell", "Objective-C", "Solidity",
    ],
    "frameworks": [
        "React", "Next.js", "Vue", "Angular", "Svelte", "Node.js", "Express", "Django", "Flask", "FastAPI",
        "Spring", "Spring Boot", ".NET", "ASP.NET", "Rails", "Laravel", "TensorFlow", "PyTorch", "Keras",
        "scikit-learn", "Pandas", "NumPy", "Matplotlib", "Tailwind", "Bootstrap", "jQuery", "Flutter",
        "React Native", "Unity", "Unreal Engine", "Hadoop", "Spark", "Airflow", "dbt", "LangChain",
        "Hugging Face", "OpenCV", "ROS", "Selenium", "Jest", "Pytest", "JUnit", "GraphQL", "Redux",
    ],
    "tools": [
        "Git", "GitHub", "GitLab", "Docker", "Kubernetes", "AWS", "Azure", "GCP", "Google Cloud",
        "Firebase", "Linux", "Jenkins", "GitHub Actions", "Terraform", "Ansible", "PostgreSQL", "MySQL",
        "MongoDB", "Redis", "SQLite", "Snowflake", "Tableau", "Power BI", "Excel", "Jira", "Confluence",
        "Figma", "SolidWorks", "AutoCAD", "LabVIEW", "Simulink", "ANSYS", "Arduino", "Raspberry Pi",
        "Salesforce", "SAP", "Postman", "VS Code", "Jupyter", "Databricks", "BigQuery", "Kafka",
        "Elasticsearch", "Nginx", "CI/CD", "REST", "REST APIs", "Microservices", "Agile", "Scrum",
    ],
    "other": [
        "Machine Learning", "Deep Learning", "Data Analysis", "Data Science", "Data Visualization",
        "Statistics", "NLP", "Computer Vision", "Cybersecurity", "Networking", "Embedded Systems",
        "Cloud Computing", "DevOps", "UI/UX", "Product Management", "Project Management",
        "Technical Writing", "Financial Modeling", "Accounting", "Marketing", "SEO", "CAD", "PLC",
        "Six Sigma", "Lean", "Supply Chain", "Quality Assurance", "Test Automation", "Penetration Testing",
        "Mobile Development", "Web Development", "Full Stack", "Backend", "Frontend", "ETL",
        "A/B Testing", "Public Speaking", "Leadership", "Communication", "Research",
    ],
}

ALL_SKILLS: list[str] = [s for group in SKILL_VOCAB.values() for s in group]

# Mild + strong profanity, used for GitHub commit/README/bio scans and footprint triage.
PROFANITY: list[str] = [
    "fuck", "fucking", "fucked", "shit", "shitty", "bitch", "asshole", "bastard", "dick", "cunt",
    "piss", "pissed", "crap", "damn", "wtf", "stfu", "motherfucker", "bullshit", "dumbass", "retard",
    "slut", "whore", "fag", "nigger", "nigga",
]

UNPROFESSIONAL_EMAIL_TERMS: list[str] = [
    "sexy", "hot", "babe", "baby", "420", "69", "weed", "stoner", "party", "drunk", "beer", "booty",
    "thug", "gangsta", "killer", "princess", "cutie", "lover", "xxx", "lol", "lmao", "swag", "dank",
    "boss", "playa", "player", "baller", "hottie", "freak", "devil", "sinner",
]

# Words in a search hit that suggest content worth a human look in a footprint audit.
RISKY_CONTENT_TERMS: list[str] = [
    "arrest", "arrested", "charged", "mugshot", "lawsuit", "plagiarism", "academic misconduct",
    "suspended", "expelled", "dui", "drunk", "racist", "harassment", "fight", "police", "court",
    "onlyfans", "nsfw", "hate", "slur", "offensive", "controversy", "fired",
]

INTERN_KEYWORDS = ["intern", "internship", "co-op", "coop", "co op", "student", "summer analyst", "apprentice"]
COOP_KEYWORDS = ["co-op", "coop", "co op"]
