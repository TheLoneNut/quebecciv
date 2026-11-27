"""Population growth: one helper shared by cities.py, states.py and counties.py.

growth = population(latest) / population(2021) - 1, both from the same Statistics Canada estimate series (July 1st
estimates on the 2021 boundaries), so there is no border change between the two years.

It is null (never a guess) when either population is missing or |growth| > MAX_GROWTH, a cap kept as a last sanity
check: no area of the province gains or loses a quarter of its people in four years.
"""

from __future__ import annotations

MAX_GROWTH = 0.25
BASELINE_YEAR = 2021


def rate(latest: float | None, earlier: float | None) -> float | None:
    """latest / earlier - 1, rounded; None if either is missing or |rate| > MAX_GROWTH."""
    if not latest or not earlier:
        return None
    g = latest / earlier - 1
    return round(g, 4) if abs(g) <= MAX_GROWTH else None
