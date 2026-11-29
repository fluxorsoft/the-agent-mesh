"""UK bank details for Presidio: the gap Model Armor's basic SDP left open in spike 1.

A sort code (12-34-56 or 12 34 56) and an 8-digit account number. Both are only scored high when a
context word is near ("sort code", "account"), so an 8-digit order number on its own scores low.
"""
from presidio_analyzer import Pattern, PatternRecognizer


def uk_recognisers() -> list[PatternRecognizer]:
    sort_code = PatternRecognizer(
        supported_entity="UK_SORT_CODE",
        patterns=[Pattern("sort code", r"\b\d{2}[- ]\d{2}[- ]\d{2}\b", 0.3)],
        context=["sort", "sort code", "sortcode", "bank"],
    )
    account = PatternRecognizer(
        supported_entity="UK_BANK_ACCOUNT",
        patterns=[Pattern("uk account number", r"\b\d{8}\b", 0.2)],
        context=["account", "account number", "acc", "a/c"],
    )
    nino = PatternRecognizer(
        supported_entity="UK_NINO",
        patterns=[Pattern("national insurance", r"\b[A-CEGHJ-PR-TW-Z]{2}\s?\d{2}\s?\d{2}\s?\d{2}\s?[A-D]\b", 0.5)],
        context=["national insurance", "ni number", "nino"],
    )
    return [sort_code, account, nino]
