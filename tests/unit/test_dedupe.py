from scout.analysis.dedupe import head_noun_matches, merge_postings, title_matches
from scout.schemas import Posting


def posting(id_: str, title: str, company: str = "Acme", city: str = "Austin") -> Posting:
    return Posting(id=id_, title=title, company=company, location=city, cities=[city])


def test_drops_repeated_ids():
    merged = merge_postings([posting("1", "Data Analyst")], [posting("1", "Data Analyst")])
    assert [p.id for p in merged] == ["1"]


def test_multi_city_repost_collapses_and_keeps_cities():
    merged = merge_postings(
        [],
        [
            posting("1", "Staff Engineer", city="Austin"),
            posting("2", "Staff  engineer", city="Dallas"),
        ],
    )
    assert len(merged) == 1
    assert merged[0].cities == ["Austin", "Dallas"]


def test_same_title_different_company_is_kept():
    merged = merge_postings(
        [], [posting("1", "Data Analyst", "A"), posting("2", "Data Analyst", "B")]
    )
    assert len(merged) == 2


def test_merge_does_not_mutate_inputs():
    existing = [posting("1", "Data Analyst", city="Austin")]
    merge_postings(existing, [posting("2", "Data Analyst", city="Dallas")])
    assert existing[0].cities == ["Austin"]


def test_head_noun_matches_last_query_word():
    assert head_noun_matches("Welder (Diving Projects)", "Underwater Welder")
    assert not head_noun_matches("Commercial Diver", "Underwater Welder")
    assert not head_noun_matches("Welder", "")


def test_title_matches_all_words_with_prefixes():
    assert title_matches("Senior Data Analyst II", ["Data Analyst"])
    assert title_matches("Software Engineering Lead", ["Software Engineer"])
    assert not title_matches("Data Scientist", ["Data Analyst"])
    assert title_matches("Business Intelligence Analyst", ["Data Analyst", "Intelligence Analyst"])
