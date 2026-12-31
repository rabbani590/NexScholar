"""The shape of what the API answers.

Most endpoints put their answer together as a dict. ``responses=says(Shape)`` writes its shape into the OpenAPI
schema without touching the answer: nothing is filtered, and an unforeseen value is not an error for the user.
The tests compare every answer they get with the schema (tests/shapes.py), and the website's types are made from it.

In a shape, a field with a default may be missing from the answer. One without a default is always there.
"""

from typing import Annotated, Any, get_args, get_type_hints

from pydantic import BaseModel, TypeAdapter, create_model


class Answer(BaseModel):
    pass


class Listed[T](Answer):
    items: list[T]
    total: int


def says(shape: Any, status: int = 200) -> dict[int | str, dict[str, Any]]:
    return {status: {"model": shape}}


def columns(model: type, names: str) -> type[Answer]:
    """The named columns of a table as fields, with the types of the table."""
    hints = get_type_hints(model)
    fields: dict[str, Any] = {n: (get_args(hints[n])[0], ...) for n in names.split()}
    return create_model(f"{model.__name__}Columns", __base__=Answer, __module__=model.__module__, **fields)


class _Shown:
    def __init__(self, shape: Any):
        self.shape = shape

    def __get_pydantic_json_schema__(self, _, handler):
        return handler(TypeAdapter(self.shape).core_schema)


def shown(loose: Any, shape: Any) -> Any:
    """A JSON column inside a response_model: checked as loosely as before, described exactly in the schema."""
    return Annotated[loose, _Shown(shape)]
