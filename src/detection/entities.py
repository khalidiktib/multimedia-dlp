
import re
import unicodedata


PATTERNS = {
    "CIN": (
        r"\bCIN\s*[:\-]?\s*"
        r"([A-Z]{1,2}[ \t]*\d{5,8})\b"
    ),

    "EMAIL": (
        r"\b[A-Z0-9._%+-]+@"
        r"[A-Z0-9.-]+\.[A-Z]{2,}\b"
    ),

    "PHONE": (
        r"(?<![\w+])"
        r"(?:"
        r"\+1[ .-]*\d{3}[ .-]*\d{3}[ .-]*\d{4}"
        r"|"
        r"(?:\+212|0)[ .-]*[5-7]"
        r"(?:[ .-]*\d){8}"
        r")"
        r"(?!\w)"
    ),

    "IBAN": (
        r"\bFR[ \t]*\d{2}"
        r"(?:[ \t]*[A-Z0-9]){23}"
        r"(?![A-Z0-9])"
    ),

    "RIB": (
        r"\bRIB[ \t]*[:\-]?[ \t]*"
        r"((?:\d[ \t]*){24})"
        r"(?![ \t]*\d)"
    ),
}


KEYWORDS = [
    "confidentiel",
    "strictement confidentiel",
    "usage interne",
    "enterprise portal",
    "customer information",
    "releve bancaire",
    "secret professionnel",
]


def validate_iban(iban):
    iban = re.sub(r"\s+", "", iban).upper()

    # French IBAN format
    if not re.fullmatch(r"FR\d{2}[A-Z0-9]{23}", iban):
        return False

    rearranged = iban[4:] + iban[:4]

    numeric = "".join(
        str(ord(char) - 55) if char.isalpha() else char
        for char in rearranged
    )

    return int(numeric) % 97 == 1


def normalize_text(text):
    text = unicodedata.normalize("NFKD", text)

    return "".join(
        char for char in text
        if not unicodedata.combining(char)
    ).lower()


def detect_entities(text):
    entities = {}

    for entity_type, pattern in PATTERNS.items():

        matches = re.findall(
            pattern,
            text,
            flags=re.IGNORECASE
        )

        if entity_type in ["CIN", "IBAN", "RIB"]:
            matches = [
                re.sub(r"\s+", "", value).upper()
                for value in matches
            ]

        if entity_type == "PHONE":
            matches = [
                re.sub(r"[ .-]", "", value)
                for value in matches
            ]

        if entity_type == "EMAIL":
            matches = [value.lower() for value in matches]

        if entity_type == "IBAN":
            matches = [
                value for value in matches
                if validate_iban(value)
            ]

        entities[entity_type] = sorted(set(matches))

    normalized = normalize_text(text)

    entities["KEYWORD"] = [
        keyword for keyword in KEYWORDS
        if keyword in normalized
    ]

    return entities


def summarize_entities(entities):
    return {
        entity_type: len(values)
        for entity_type, values in entities.items()
    }
