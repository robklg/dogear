"""The base of every generated model of the HTTP contract."""

import re
from datetime import date
from typing import get_args

from pydantic import AwareDatetime, BaseModel, TypeAdapter, model_validator

# The date of a moment in RFC 3339 and the sign after it. Pydantic also reads
# a text of digits, as the seconds since 1970.
DATE = re.compile(r"\d{4}-\d{2}-\d{2}[Tt ]")
FULL_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
PROPERTIES = TypeAdapter(dict[str, object])


def is_converted(annotation: object, value: object) -> bool:
    """Whether Pydantic would convert a value that has another type than the contract names."""
    # An optional property has a union with None as its type.
    named: tuple[object, ...] = (annotation, *get_args(annotation))
    if AwareDatetime in named:
        return isinstance(value, int | float) or (
            isinstance(value, str) and DATE.match(value) is None
        )
    if date in named:
        return isinstance(value, int | float) or (
            isinstance(value, str) and FULL_DATE.fullmatch(value) is None
        )
    return int in named and isinstance(value, str | bool)


class ContractModel(BaseModel):
    """Refuses a value of another type than the contract names."""

    @model_validator(mode="before")
    @classmethod
    def has_the_types_of_the_contract(cls, body: object) -> object:
        if not isinstance(body, dict):
            return body
        values = PROPERTIES.validate_python(body)
        for name, field in cls.model_fields.items():
            if is_converted(field.annotation, values.get(name)):
                raise ValueError("a value has another type than the contract names")
        return values
