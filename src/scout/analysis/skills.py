"""Skill canonicalisation and counting (each skill counted once per posting)."""

import re
from collections import Counter, defaultdict

from scout.schemas.analysis import CountShare, PostingExtraction, SkillStats

TOP_SKILLS = 15

_KEY_CHARS = re.compile(r"[^a-z0-9+#]")

# Merge key -> canonical display name. Keys are lowercase with spaces/dots/hyphens removed,
# so "Power BI", "PowerBI" and "power-bi" already share the key "powerbi".
ALIASES: dict[str, str] = {
    "postgres": "PostgreSQL",
    "postgresql": "PostgreSQL",
    "postgressql": "PostgreSQL",
    "excel": "Excel",
    "msexcel": "Excel",
    "microsoftexcel": "Excel",
    "advancedexcel": "Excel",
    "powerbi": "Power BI",
    "microsoftpowerbi": "Power BI",
    "js": "JavaScript",
    "javascript": "JavaScript",
    "ts": "TypeScript",
    "typescript": "TypeScript",
    "node": "Node.js",
    "nodejs": "Node.js",
    "react": "React",
    "reactjs": "React",
    "k8s": "Kubernetes",
    "kubernetes": "Kubernetes",
    "aws": "AWS",
    "amazonwebservices": "AWS",
    "gcp": "Google Cloud",
    "googlecloud": "Google Cloud",
    "googlecloudplatform": "Google Cloud",
    "azure": "Azure",
    "microsoftazure": "Azure",
    "mssql": "SQL Server",
    "sqlserver": "SQL Server",
    "microsoftsqlserver": "SQL Server",
    "golang": "Go",
    "csharp": "C#",
    "c#": "C#",
    "python": "Python",
    "python3": "Python",
    "ml": "Machine Learning",
    "machinelearning": "Machine Learning",
    "ai": "AI",
    "artificialintelligence": "AI",
    "cicd": "CI/CD",
    "restapi": "REST APIs",
    "restapis": "REST APIs",
    "restfulapis": "REST APIs",
    "rest": "REST APIs",
    "googleanalytics": "Google Analytics",
    "ga4": "Google Analytics",
    "tableau": "Tableau",
    "sql": "SQL",
}


# Topics rather than hireable skills; the extraction prompt asks to skip them but does not always.
GENERIC_SKILLS = {
    "analytics",
    "analysis",
    "dataanalysis",
    "dataanalytics",
    "datascience",
    "softwaredevelopment",
    "softwareengineering",
    "engineering",
    "programming",
    "coding",
    "development",
    "technology",
    "it",
    "cloud",
    "data",
}


def skill_key(name: str) -> str:
    key = _KEY_CHARS.sub("", name.lower().replace("/", ""))
    if key in ALIASES:
        return _KEY_CHARS.sub("", ALIASES[key].lower().replace("/", ""))
    return key


def compute_skills(extractions: list[PostingExtraction], role: str = "") -> SkillStats:
    """Count skills across relevant postings' extractions; share = count / analysed postings.

    Generic topics and the role's own name ("Data Analyst" for a Data Analyst search) are dropped.
    """
    excluded = GENERIC_SKILLS | {skill_key(role)}
    counts: Counter[str] = Counter()
    spellings: defaultdict[str, Counter[str]] = defaultdict(Counter)
    evidence: defaultdict[str, list[str]] = defaultdict(list)
    with_skills = 0

    for extraction in extractions:
        keys_in_posting: set[str] = set()
        for raw in extraction.skills:
            raw = raw.strip()
            key = skill_key(raw)
            if not key or key in excluded:
                continue
            spellings[key][raw] += 1
            keys_in_posting.add(key)
        if keys_in_posting:
            with_skills += 1
        for key in keys_in_posting:  # once per posting
            counts[key] += 1
            if len(evidence[key]) < 5:
                evidence[key].append(extraction.posting_id)

    base = len(extractions)
    top = [
        CountShare(
            name=display_name(key, spellings[key]),
            count=n,
            share=round(n / base, 3) if base else 0.0,
            posting_ids=evidence[key],
        )
        for key, n in counts.most_common(TOP_SKILLS)
    ]
    return SkillStats(
        analysed_postings=base,
        postings_with_skills=with_skills,
        distinct_skills=len(counts),
        top_skills=top,
    )


def display_name(key: str, spellings: Counter[str]) -> str:
    canonical = {skill_key(v): v for v in ALIASES.values()}
    if key in canonical:
        return canonical[key]
    return spellings.most_common(1)[0][0]
