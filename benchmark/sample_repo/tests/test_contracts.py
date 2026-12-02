import sqlite3

from ledger import (
    average,
    configured_password,
    discounted,
    first,
    greet,
    inclusive_range,
    is_adult,
    lookup_user,
    normalize_name,
    parse_enabled,
    percentage,
    safe_divide,
    sorted_copy,
    unique_preserving,
    within,
)


def test_arithmetic():
    assert inclusive_range(2) == [0, 1, 2]
    assert discounted(100, 0.2) == 80
    assert safe_divide(4, 2) == 2
    assert average([2, 4]) == 3
    assert percentage(1, 4) == 25


def test_collections():
    assert sorted_copy([2, 1]) == [1, 2]
    assert unique_preserving([3, 1, 3, 2]) == [3, 1, 2]
    assert first([1, 2]) == 1


def test_strings_and_bounds():
    assert normalize_name(" A ") == "a"
    assert greet("Ada") == "Hello Ada!"
    assert is_adult(20)
    assert parse_enabled("yes")
    assert within(5, 0, 10)
    assert configured_password() == ""


def test_database():
    connection = sqlite3.connect(":memory:")
    connection.execute("CREATE TABLE users(name TEXT)")
    connection.execute("INSERT INTO users VALUES (?)", ("Ada",))
    assert lookup_user(connection, "Ada") == [("Ada",)]
    connection.close()


def test_zero_total():
    assert percentage(1, 0) == 0
