"""Rule-based hiring outlook (docs/DECISIONS.md D10).

Job ads measure demand, not talent supply, so the rating is a transparent heuristic: each signal
adds +1 (pressure on hiring), 0 or -1, and the total maps to a rating.
"""

from scout.config import MIN_POSTINGS
from scout.schemas.analysis import MarketStats
from scout.schemas.brief import Confidence, OutlookAssessment, OutlookRating

# Signal thresholds
HIGH_DEMAND_SHARE = 0.02  # role is >= 2% of all local ads
LOW_DEMAND_SHARE = 0.005
HIGH_FRESH_SHARE = 0.5  # >= half the ads posted in the last 7 days
LOW_FRESH_SHARE = 0.2
HIGH_PAY_PREMIUM = 1.5  # role pays >= 1.5x the local average ad
LOW_PAY_PREMIUM = 1.0
HIGH_SENIOR_SHARE = 0.6
HIGH_VOLUME = 100  # relevant postings competing for the same profile
MIN_POSTINGS_FOR_RATING = 10

# Score -> rating
HARD_TO_FILL_AT = 3
COMPETITIVE_AT = 1


def assess_outlook(stats: MarketStats) -> OutlookAssessment:
    g, d = stats.signals, stats.demand
    signals: list[str] = []
    score = 0
    available = 0

    def add(points: int, text: str) -> None:
        nonlocal score
        score += points
        signals.append(f"{text} ({points:+d})")

    if g.demand_share is not None:
        available += 1
        pct = f"{g.demand_share:.1%}"
        if g.demand_share >= HIGH_DEMAND_SHARE:
            add(1, f"High demand: this role is {pct} of all local job ads")
        elif g.demand_share < LOW_DEMAND_SHARE:
            add(-1, f"Low demand share: {pct} of all local job ads")
        else:
            add(0, f"Moderate demand share: {pct} of all local job ads")

    if d.relevant_postings:
        available += 1
        fresh = f"{g.share_last_7d:.0%}"
        if g.share_last_7d >= HIGH_FRESH_SHARE:
            add(1, f"Active hiring: {fresh} of postings are from the last 7 days")
        elif g.share_last_7d < LOW_FRESH_SHARE:
            add(-1, f"Slow hiring activity: {fresh} of postings are from the last 7 days")
        else:
            add(0, f"Steady hiring activity: {fresh} of postings are from the last 7 days")

    if g.pay_premium is not None:
        available += 1
        if g.pay_premium >= HIGH_PAY_PREMIUM:
            add(1, f"Pay premium: advertised pay is {g.pay_premium:.2f}x the local average ad")
        elif g.pay_premium <= LOW_PAY_PREMIUM:
            add(-1, f"No pay premium: advertised pay is {g.pay_premium:.2f}x the local average ad")
        else:
            add(0, f"Modest pay premium: {g.pay_premium:.2f}x the local average ad")

    if g.senior_share is not None:
        available += 1
        if g.senior_share >= HIGH_SENIOR_SHARE:
            add(
                1,
                f"Experienced profile: {g.senior_share:.0%} of postings stating a level are senior or above",
            )
        else:
            add(
                0,
                f"Mixed seniority: {g.senior_share:.0%} of postings stating a level are senior or above",
            )

    if d.relevant_postings:
        available += 1
        if d.relevant_postings >= HIGH_VOLUME:
            add(
                1,
                f"Crowded market: {d.relevant_postings} postings from {d.unique_employers} employers",
            )
        else:
            add(0, f"{d.relevant_postings} postings from {d.unique_employers} employers")

    if d.relevant_postings < MIN_POSTINGS_FOR_RATING:
        rating: OutlookRating = "Competitive"
        confidence: Confidence = "Low"
        reason = (
            f"Only {d.relevant_postings} relevant postings were found, too few to judge; "
            "Competitive is a neutral default."
        )
    else:
        if score >= HARD_TO_FILL_AT:
            rating = "Hard to fill"
        elif score >= COMPETITIVE_AT:
            rating = "Competitive"
        else:
            rating = "Favourable"
        if d.relevant_postings >= HIGH_VOLUME and available == 5:
            confidence = "High"
        elif d.relevant_postings >= MIN_POSTINGS and available >= 3:
            confidence = "Medium"
        else:
            confidence = "Low"
        drivers = [s.rsplit(" (", 1)[0] for s in signals if not s.endswith("(+0)")]
        reason = f"Outlook score {score} from {available} market signals: " + (
            "; ".join(drivers) if drivers else "no signal points strongly either way"
        )
    return OutlookAssessment(
        rating=rating, confidence=confidence, score=score, signals=signals, default_reason=reason
    )
