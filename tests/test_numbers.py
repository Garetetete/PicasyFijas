import pytest
from app.numbers import validate_number, calculate_picas_fijas


# -------------------------------------------------------------------
# validate_number
# -------------------------------------------------------------------

def test_digits_only():
    assert validate_number("1234") == True
    assert validate_number("12a4") == False


def test_length():
    assert validate_number("1234") == True
    assert validate_number("123") == False
    assert validate_number("12345") == False


def test_unique_digits():
    assert validate_number("1234") == True
    assert validate_number("1123") == False
    assert validate_number("1233") == False


def test_all_same_digit():
    assert validate_number("1111") == False


def test_empty_string():
    assert validate_number("") == False


def test_valid_boundary_digits():
    assert validate_number("0123") == True
    assert validate_number("6789") == True


# -------------------------------------------------------------------
# calculate_picas_fijas
# -------------------------------------------------------------------

def test_all_fijas():
    result = calculate_picas_fijas("1234", "1234")
    assert result == {"picas": 0, "fijas": 4}


def test_all_picas():
    # Every digit is in secret but none in correct position
    result = calculate_picas_fijas("1234", "2143")
    assert result == {"picas": 4, "fijas": 0}


def test_mixed_picas_fijas():
    result = calculate_picas_fijas("1234", "1243")
    assert result == {"picas": 2, "fijas": 2}


def test_no_match():
    result = calculate_picas_fijas("1234", "5678")
    assert result == {"picas": 0, "fijas": 0}


def test_one_fija():
    result = calculate_picas_fijas("1234", "1567")
    assert result == {"picas": 0, "fijas": 1}


def test_one_pica():
    result = calculate_picas_fijas("1234", "5612")
    assert result == {"picas": 2, "fijas": 0}


def test_picas_fijas_independent():
    # secret=9012 guess=5678 => no digits in common
    result = calculate_picas_fijas("9012", "5678")
    assert result == {"picas": 0, "fijas": 0}
