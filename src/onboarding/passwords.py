"""Secure temporary-password generation (Day 3, task 5).

Policy: 14+ characters, drawn from all four character classes (upper, lower,
digit, symbol), with change-at-first-sign-in enforced by the caller via
`forceChangePasswordNextSignIn` on the Graph user-creation payload.
"""

from __future__ import annotations

import secrets
import string

MIN_LENGTH = 14

_UPPER = string.ascii_uppercase
_LOWER = string.ascii_lowercase
_DIGITS = string.digits
_SYMBOLS = "!@#$%^&*-_=+?"
_ALL = _UPPER + _LOWER + _DIGITS + _SYMBOLS


def generate_temp_password(length: int = MIN_LENGTH) -> str:
    """Generate a cryptographically random temporary password guaranteed to
    contain all four character classes.

    One character is drawn from each class first (`required`) so the
    complexity guarantee never depends on luck, then the rest of the length
    is filled from the combined alphabet (`remainder`). The two lists are
    concatenated and Fisher-Yates shuffled (using `secrets.randbelow` rather
    than `random.shuffle`, since this is a real credential) so the four
    guaranteed characters aren't predictably in the first four positions.
    """
    if length < MIN_LENGTH:
        raise ValueError(f"Password length must be at least {MIN_LENGTH}")

    required = [
        secrets.choice(_UPPER),
        secrets.choice(_LOWER),
        secrets.choice(_DIGITS),
        secrets.choice(_SYMBOLS),
    ]
    remainder = [secrets.choice(_ALL) for _ in range(length - len(required))]

    password = required + remainder
    for i in range(len(password) - 1, 0, -1):
        j = secrets.randbelow(i + 1)
        password[i], password[j] = password[j], password[i]

    return "".join(password)


def meets_policy(password: str) -> bool:
    """True if `password` satisfies the same length + character-class rules
    generate_temp_password() enforces by construction. Useful for validating
    a password that came from elsewhere (e.g. a test fixture or user input)."""
    return (
        len(password) >= MIN_LENGTH
        and any(c in _UPPER for c in password)
        and any(c in _LOWER for c in password)
        and any(c in _DIGITS for c in password)
        and any(c in _SYMBOLS for c in password)
    )
