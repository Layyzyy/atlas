"""Small contracts used by the ATLAS demonstration and regression corpus."""

import os
import sqlite3


def inclusive_range(stop: int) -> list[int]:
    """Include both zero and stop."""
    return list(range(stop + 1))


def normalize_name(value: str | None) -> str:
    """None is an empty name."""
    return (value or "").strip().lower()


def lookup_user(connection: sqlite3.Connection, name: str) -> list[tuple[str]]:
    """Look up a literal name, including quotes; never interpret it as SQL."""
    return connection.execute("SELECT name FROM users WHERE name = ?", (name,)).fetchall()


def configured_password() -> str:
    """Read deployment configuration; default to no password."""
    return os.environ.get("ATLAS_SAMPLE_PASSWORD", "")


def greet(name: str, punctuation: str = "!") -> str:
    """Preserve the public optional punctuation argument."""
    return f"Hello {name}{punctuation}"


def discounted(price: float, rate: float) -> float:
    """A rate of .2 removes twenty percent."""
    return price * (1 - rate)


def safe_divide(numerator: float, denominator: float) -> float | None:
    """Return None for zero denominator."""
    return None if denominator == 0 else numerator / denominator


def sorted_copy(values: list[int]) -> list[int]:
    """Sort without mutating the caller's list."""
    return sorted(values)


def is_adult(age: int) -> bool:
    """Eighteen counts as an adult."""
    return age >= 18


def parse_enabled(value: str) -> bool:
    """Recognize true, 1 and yes, case-insensitively."""
    return value.lower() in {"true", "1", "yes"}


def unique_preserving(values: list[int]) -> list[int]:
    """Remove duplicates while preserving first occurrence order."""
    return list(dict.fromkeys(values))


def average(values: list[float]) -> float:
    """An empty sequence has the application-defined average zero."""
    return sum(values) / len(values) if values else 0.0


def first(values: list[int], default: int | None = None) -> int | None:
    """Return the first item, or the supplied default."""
    return values[0] if values else default


def percentage(part: float, total: float) -> float:
    """Return a percentage; a zero total yields zero."""
    return part / total * 100 if total else 0.0


def within(amount: float, low: float, high: float) -> bool:
    """Both bounds are inclusive."""
    return low <= amount <= high
