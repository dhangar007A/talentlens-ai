from scout.analysis.skills import compute_skills, skill_key
from scout.schemas.analysis import PostingExtraction


def ext(id_: str, *skills: str) -> PostingExtraction:
    return PostingExtraction(
        posting_id=id_, is_relevant=True, skills=list(skills), seniority=None, work_mode=None
    )


def test_spelling_variants_share_a_key():
    assert skill_key("Postgres") == skill_key("PostgreSQL") == skill_key("postgresql")
    assert skill_key("Power BI") == skill_key("PowerBI") == skill_key("power-bi")
    assert skill_key("Node.js") == skill_key("NodeJS")
    assert skill_key("C#") != skill_key("C++")


def test_counted_once_per_posting_and_merged_across_spellings():
    stats = compute_skills(
        [ext("1", "Postgres", "PostgreSQL", "SQL"), ext("2", "postgresql"), ext("3", "Excel")]
    )
    top = {s.name: s for s in stats.top_skills}
    assert top["PostgreSQL"].count == 2
    assert top["PostgreSQL"].posting_ids == ["1", "2"]
    assert top["PostgreSQL"].share == round(2 / 3, 3)
    assert stats.distinct_skills == 3


def test_unknown_skill_uses_most_common_spelling():
    stats = compute_skills([ext("1", "dbt"), ext("2", "dbt"), ext("3", "DBT")])
    assert stats.top_skills[0].name == "dbt"
    assert stats.top_skills[0].count == 3


def test_generic_topics_and_role_name_are_dropped():
    stats = compute_skills(
        [ext("1", "Data Analysis", "data science", "Analytics", "SQL", "Data Analyst")],
        role="Data Analyst",
    )
    assert [s.name for s in stats.top_skills] == ["SQL"]


def test_empty_inputs():
    stats = compute_skills([])
    assert stats.analysed_postings == 0 and stats.top_skills == []
    stats = compute_skills([ext("1"), ext("2", " ")])
    assert stats.postings_with_skills == 0
