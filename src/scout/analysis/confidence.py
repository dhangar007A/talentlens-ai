"""Confidence tags. Thresholds and their justification: docs/DECISIONS.md D9."""

from scout.schemas.brief import Confidence

# Supporting postings
HIGH_POSTINGS = 30
MEDIUM_POSTINGS = 10
# Disclosed salaries behind a pay band
HIGH_SALARIES = 20
MEDIUM_SALARIES = 8
# A middle-50% range wider than this fraction of the median is "mixed evidence"
WIDE_SPREAD = 0.6

_LEVELS: list[Confidence] = ["Low", "Medium", "High"]


def downgrade(level: Confidence) -> Confidence:
    return _LEVELS[max(0, _LEVELS.index(level) - 1)]


def cap(level: Confidence, maximum: Confidence) -> Confidence:
    return _LEVELS[min(_LEVELS.index(level), _LEVELS.index(maximum))]


def volume_confidence(n: int, what: str = "postings") -> tuple[Confidence, str]:
    if n >= HIGH_POSTINGS:
        return "High", f"{n} {what} (High at {HIGH_POSTINGS}+)"
    if n >= MEDIUM_POSTINGS:
        return "Medium", f"{n} {what} (High needs {HIGH_POSTINGS}+)"
    return "Low", f"only {n} {what} (Medium needs {MEDIUM_POSTINGS}+)"


def salary_confidence(
    used: int, p25: float | None, median: float | None, p75: float | None
) -> tuple[Confidence, str]:
    if used >= HIGH_SALARIES:
        level, reason = "High", f"{used} disclosed salaries (High at {HIGH_SALARIES}+)"
    elif used >= MEDIUM_SALARIES:
        level, reason = "Medium", f"{used} disclosed salaries (High needs {HIGH_SALARIES}+)"
    else:
        level, reason = "Low", f"only {used} disclosed salaries (Medium needs {MEDIUM_SALARIES}+)"
    if median and p25 is not None and p75 is not None and (p75 - p25) / median > WIDE_SPREAD:
        level = downgrade(level)
        reason += "; downgraded because the middle 50% range is wide"
    return level, reason
