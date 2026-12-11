"""PII redaction applied before transcription is stored or sent to an LLM."""

from __future__ import annotations

import re

SSN_PATTERN = re.compile(r"\b\d{3}[- ]\d{2}[- ]\d{4}\b")
CARD_CANDIDATE = re.compile(r"(?<!\d)(?:\d[ -]?){13,19}(?!\d)")

REDACTED_SSN = "[REDACTED_SSN]"
REDACTED_CARD = "[REDACTED_CARD]"


def _luhn_valid(number: str) -> bool:
    digits = [int(char) for char in number]
    checksum = 0
    parity = len(digits) % 2
    for index, digit in enumerate(digits):
        if index % 2 == parity:
            digit *= 2
            if digit > 9:
                digit -= 9
        checksum += digit
    return checksum % 10 == 0


def _redact_card(match: re.Match[str]) -> str:
    raw = match.group(0)
    digits = re.sub(r"\D", "", raw)
    if 13 <= len(digits) <= 19 and _luhn_valid(digits):
        return REDACTED_CARD
    return raw


def redact_pii(text: str) -> str:
    if not text:
        return text
    redacted = SSN_PATTERN.sub(REDACTED_SSN, text)
    return CARD_CANDIDATE.sub(_redact_card, redacted)
