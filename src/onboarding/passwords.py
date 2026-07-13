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
    """Generate a temporary password meeting the minimum-complexity policy."""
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
    return (
        len(password) >= MIN_LENGTH
        and any(c in _UPPER for c in password)
        and any(c in _LOWER for c in password)
        and any(c in _DIGITS for c in password)
        and any(c in _SYMBOLS for c in password)
    )
