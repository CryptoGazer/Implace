"""Autumn/winter vaccination seasons (influenza, COVID-19)."""

from datetime import date


def season_start(as_of: date, start: dict) -> date:
    """First day of the season `as_of` belongs to (a season runs from `start` to the next one)."""
    this_year = date(as_of.year, start["month"], start["day"])
    return this_year if as_of >= this_year else date(as_of.year - 1, start["month"], start["day"])


def in_season(day: date, as_of: date, start: dict) -> bool:
    return season_start(as_of, start) <= day <= as_of


def recommended_from(as_of: date, start: dict, rec: dict) -> date:
    return date(season_start(as_of, start).year, rec["month"], rec["day"])
