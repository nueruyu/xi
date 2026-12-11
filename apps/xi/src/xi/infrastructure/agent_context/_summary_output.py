def require_nonblank(value: str) -> str:
    if not value.strip():
        raise ValueError("The summary field must not be blank.")
    return value


def require_single_line(value: str) -> str:
    require_nonblank(value)
    if value.splitlines() != [value]:
        raise ValueError("The summary title must be a single line.")
    return value
