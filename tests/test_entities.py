
from src.detection.entities import (
    detect_entities,
    validate_iban
)


def test_valid_iban():
    assert validate_iban(
        "FR14 2004 1010 0505 0001 3M02 606"
    )


def test_invalid_iban():
    assert not validate_iban(
        "FR00 2004 1010 0505 0001 3M02 606"
    )


def test_cin():
    result = detect_entities("CIN : ZZ900021")
    assert result["CIN"] == ["ZZ900021"]


def test_email():
    result = detect_entities("demo21@example.invalid")
    assert result["EMAIL"] == [
        "demo21@example.invalid"
    ]


def test_phone():
    result = detect_entities(
        "Telephone : +1 202 555 0121"
    )
    assert result["PHONE"] == ["+12025550121"]


def test_moroccan_phone():
    result = detect_entities("+212 6 00 00 00 00")
    assert result["PHONE"] == ["+212600000000"]


def test_rib():
    result = detect_entities("RIB : " + "0" * 24)
    assert result["RIB"] == ["0" * 24]


def test_neutral():
    result = detect_entities(
        "Une belle journee ensoleillee."
    )
    assert all(
        len(values) == 0
        for values in result.values()
    )


def test_keyword():
    result = detect_entities("Document confidentiel")
    assert "confidentiel" in result["KEYWORD"]
