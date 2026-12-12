"""Posting deduplication (docs/DECISIONS.md D6)."""

import re

from scout.schemas.posting import Posting

_NON_ALNUM = re.compile(r"[^a-z0-9]+")


def _norm(text: str | None) -> str:
    return _NON_ALNUM.sub(" ", (text or "").lower()).strip()


def dedupe_key(posting: Posting) -> tuple[str, str]:
    """Same normalised title at the same company = one requisition, even across cities."""
    return _norm(posting.title), _norm(posting.company)


def merge_postings(existing: list[Posting], new: list[Posting]) -> list[Posting]:
    """Append `new` to `existing`, dropping repeats by id and by (title, company).

    Repeats keep the first posting and add the repeat's city to `cities`.
    """
    merged = [p.model_copy(deep=True) for p in existing]
    by_id = {p.id: p for p in merged}
    by_key = {dedupe_key(p): p for p in merged}

    for posting in new:
        if posting.id in by_id:
            continue
        key = dedupe_key(posting)
        if key in by_key:
            keeper = by_key[key]
            for city in posting.cities:
                if city not in keeper.cities:
                    keeper.cities.append(city)
            by_id[posting.id] = keeper
            continue
        copy = posting.model_copy(deep=True)
        merged.append(copy)
        by_id[copy.id] = copy
        by_key[key] = copy
    return merged


def head_noun_matches(title: str, query: str) -> bool:
    """True if the title contains the query's last word (its head noun: 'Welder', 'Analyst')."""
    words = _norm(query).split()
    return bool(words) and any(tw.startswith(words[-1]) for tw in _norm(title).split())


def title_matches(title: str, variants: list[str]) -> bool:
    """True if every word of at least one title variant appears in the posting title.

    Word matching is by prefix so 'engineer' matches 'engineering' and 'analyst' matches 'analysts'.
    """
    title_words = _norm(title).split()
    for variant in variants:
        words = _norm(variant).split()
        if words and all(any(tw.startswith(w) for tw in title_words) for w in words):
            return True
    return False
