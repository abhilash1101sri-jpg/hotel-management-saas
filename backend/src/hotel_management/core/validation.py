def normalize_email(value: str) -> str:
    normalized = value.strip().casefold()
    if normalized.count("@") != 1 or any(
        character.isspace() or not character.isprintable() for character in normalized
    ):
        raise ValueError("A valid email address is required.")
    return normalized
