import os


def parse_bool_env(key: str, default: bool = False) -> bool:
    """Parse a boolean environment variable, case-insensitively.

    Returns `default` if the variable is not set.
    Accepts 'true' or 'false' in any casing (e.g. 'True', 'TRUE', 'false').
    """
    value = os.getenv(key)
    if value is None:
        return default
    return value.strip().lower() == "true"
