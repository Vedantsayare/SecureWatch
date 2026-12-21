"""Password policy, shared by the API, the seed and the command line."""

import re

MIN_LENGTH = 10
MAX_LENGTH = 128

# Words that make a password guessable even when it satisfies the character classes.
COMMON = {
    "password", "passw0rd", "p@ssw0rd", "p@ssword", "welcome", "letmein", "qwerty", "iloveyou",
    "admin", "administrator", "changeme", "securewatch", "monkey", "dragon", "football",
    "baseball", "sunshine", "princess", "master", "trustno1", "abc123", "123456",
}  # fmt: skip


def _core(password: str) -> str:
    """Lower-case and strip the digits and symbols people append to common words."""
    return re.sub(r"[\W\d_]+$", "", re.sub(r"^[\W\d_]+", "", password.lower()))


def password_problems(password: str, username: str = "") -> list[str]:
    """Return every unmet rule, phrased to follow the word 'password'."""
    problems = []
    if len(password) < MIN_LENGTH:
        problems.append(f"must be at least {MIN_LENGTH} characters")
    if len(password) > MAX_LENGTH:
        problems.append(f"must be at most {MAX_LENGTH} characters")
    if not re.search(r"[A-Z]", password):
        problems.append("needs an upper-case letter")
    if not re.search(r"[a-z]", password):
        problems.append("needs a lower-case letter")
    if not re.search(r"\d", password):
        problems.append("needs a digit")
    if not re.search(r"[^\w\s]|_", password):
        problems.append("needs a symbol")
    if username and username.lower() in password.lower():
        problems.append("must not contain the username")
    if _core(password) in COMMON or password.lower() in COMMON:
        problems.append("is too common")
    return problems
