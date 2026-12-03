"""Curated sample-only recipes. NOT learned inference or an unbiased evaluation set."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Recipe:
    id: str
    symbol: str
    good: str
    bad: str
    assertion: str
    title: str
    category: str = "bug"
    path: str = "ledger.py"

    @property
    def test_code(self) -> str:
        return (
            "import ledger\n\ndef test_atlas_contract():\n"
            + "\n".join("    " + row for row in self.assertion.splitlines())
            + "\n"
        )


RECIPES = [
    Recipe(
        "01-off-by-one",
        "inclusive_range",
        "return list(range(stop + 1))",
        "return list(range(stop))",
        "assert ledger.inclusive_range(0) == [0]",
        "Inclusive range drops its endpoint",
    ),
    Recipe(
        "02-none",
        "normalize_name",
        'return (value or "").strip().lower()',
        "return value.strip().lower()",
        'assert ledger.normalize_name(None) == ""',
        "None name no longer normalizes",
    ),
    Recipe(
        "03-sql-injection",
        "lookup_user",
        'return connection.execute("SELECT name FROM users WHERE name = ?", (name,)).fetchall()',
        """return connection.execute(f"SELECT name FROM users WHERE name = '{name}'").fetchall()""",
        """import sqlite3
+connection = sqlite3.connect(":memory:")
+connection.execute("CREATE TABLE users(name TEXT)")
+connection.execute("INSERT INTO users VALUES ('Ada')")
+assert ledger.lookup_user(connection, "' OR 1=1 --") == []""".replace("\n+", "\n"),
        "User input is interpreted as SQL",
        "security",
    ),
    Recipe(
        "04-hardcoded-secret",
        "configured_password",
        'return os.environ.get("ATLAS_SAMPLE_PASSWORD", "")',
        'return "fixture-only-not-a-secret"',
        'assert ledger.configured_password() == ""',
        "Password configuration is replaced by a hardcoded credential",
        "security",
    ),
    Recipe(
        "05-api-signature",
        "greet",
        'def greet(name: str, punctuation: str = "!") -> str:',
        'def greet(name: str) -> str:\n    punctuation = "!"',
        'import inspect\nassert "punctuation" in inspect.signature(ledger.greet).parameters',
        "Public punctuation argument was removed",
        "breaking-api",
    ),
    Recipe(
        "06-discount",
        "discounted",
        "return price * (1 - rate)",
        "return price * rate",
        "assert ledger.discounted(100, 0.2) == 80",
        "Discount returns the removed amount",
    ),
    Recipe(
        "07-zero-division",
        "safe_divide",
        "return None if denominator == 0 else numerator / denominator",
        "return numerator / denominator",
        "assert ledger.safe_divide(1, 0) is None",
        "Zero denominator raises",
    ),
    Recipe(
        "08-mutation",
        "sorted_copy",
        "return sorted(values)",
        "values.sort()\n    return values",
        "values = [2, 1]\nledger.sorted_copy(values)\nassert values == [2, 1]",
        "Sorting mutates caller data",
    ),
    Recipe(
        "09-age-boundary",
        "is_adult",
        "return age >= 18",
        "return age > 18",
        "assert ledger.is_adult(18)",
        "Adult boundary excludes eighteen",
    ),
    Recipe(
        "10-boolean",
        "parse_enabled",
        'return value.lower() in {"true", "1", "yes"}',
        "return bool(value)",
        'assert ledger.parse_enabled("false") is False',
        "False text is interpreted as enabled",
    ),
    Recipe(
        "11-order",
        "unique_preserving",
        "return list(dict.fromkeys(values))",
        "return list(set(values))",
        "assert ledger.unique_preserving([3, 1, 3, 2]) == [3, 1, 2]",
        "Deduplication loses insertion order",
    ),
    Recipe(
        "12-empty-average",
        "average",
        "return sum(values) / len(values) if values else 0.0",
        "return sum(values) / len(values)",
        "assert ledger.average([]) == 0",
        "Empty averages divide by zero",
    ),
    Recipe(
        "13-first-item",
        "first",
        "return values[0] if values else default",
        "return values[-1] if values else default",
        "assert ledger.first([1, 2]) == 1",
        "First returns the last element",
    ),
    Recipe(
        "14-percentage",
        "percentage",
        "return part / total * 100 if total else 0.0",
        "return part // total * 100 if total else 0.0",
        "assert ledger.percentage(1, 4) == 25",
        "Percentage truncates fractional ratios",
    ),
    Recipe(
        "15-range-boundary",
        "within",
        "return low <= amount <= high",
        "return low <= amount < high",
        "assert ledger.within(10, 0, 10)",
        "Inclusive upper bound is excluded",
    ),
    Recipe(
        "16-removed-test",
        "<module>",
        "\ndef test_zero_total():\n    assert percentage(1, 0) == 0\n",
        "",
        """import ast
+from pathlib import Path
+tree = ast.parse(Path("tests/test_contracts.py").read_text())
+assert any(isinstance(n, ast.FunctionDef) and n.name == "test_zero_total" for n in ast.walk(tree))""".replace(
            "\n+", "\n"
        ),
        "Zero-total regression test was removed",
        "missing-tests",
        "tests/test_contracts.py",
    ),
]
