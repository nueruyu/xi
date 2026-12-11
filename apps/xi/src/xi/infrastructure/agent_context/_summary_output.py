from typing import Annotated

from pydantic import AfterValidator, Field


def _require_nonblank(value: str) -> str:
    if not value.strip():
        raise ValueError("The summary field must not be blank.")
    return value


def _require_single_line(value: str) -> str:
    if value.splitlines() != [value]:
        raise ValueError("The summary title must be a single line.")
    return value


NonblankText = Annotated[str, Field(min_length=1), AfterValidator(_require_nonblank)]
SingleLineText = Annotated[NonblankText, AfterValidator(_require_single_line)]
