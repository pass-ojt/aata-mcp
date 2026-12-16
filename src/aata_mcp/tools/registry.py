"""Register tools written against a single typed request model.

FastMCP nests a single model parameter under its parameter name. That produces
an awkward ``{"request": {...}}`` argument object for the agent. This helper
rebuilds the signature from the model fields so the schema is flat and every
field keeps the description and constraints declared on the model.
"""

from __future__ import annotations

import inspect
from collections.abc import Callable
from typing import Annotated, Any, TypeVar, get_type_hints

from fastmcp import FastMCP
from pydantic import BaseModel

R = TypeVar("R")


def model_tool(
    mcp: FastMCP, **tool_kwargs: Any
) -> Callable[[Callable[[Any], R]], Callable[..., R]]:
    """Decorator that exposes a request model as flat tool arguments."""

    def decorator(fn: Callable[[Any], R]) -> Callable[..., R]:
        hints = get_type_hints(fn, include_extras=True)
        model = hints.get("request")
        if not (isinstance(model, type) and issubclass(model, BaseModel)):
            raise TypeError(
                f"{fn.__name__} must take one pydantic model parameter named 'request'."
            )

        parameters: list[inspect.Parameter] = []
        annotations: dict[str, Any] = {}
        for name, field in model.model_fields.items():
            annotation = Annotated[field.annotation, field]  # type: ignore[name-defined]
            annotations[name] = annotation
            default = (
                inspect.Parameter.empty
                if field.is_required()
                else field.get_default(call_default_factory=True)
            )
            parameters.append(
                inspect.Parameter(
                    name,
                    inspect.Parameter.KEYWORD_ONLY,
                    default=default,
                    annotation=annotation,
                )
            )

        def wrapper(**kwargs: Any) -> R:
            return fn(model(**kwargs))

        wrapper.__name__ = fn.__name__
        wrapper.__qualname__ = fn.__qualname__
        wrapper.__module__ = fn.__module__
        wrapper.__doc__ = fn.__doc__
        wrapper.__signature__ = inspect.Signature(  # type: ignore[attr-defined]
            parameters,
            return_annotation=hints.get("return", inspect.Signature.empty),
        )
        wrapper.__annotations__ = {
            **annotations,
            "return": hints.get("return", inspect.Signature.empty),
        }

        mcp.tool(**tool_kwargs)(wrapper)
        return wrapper

    return decorator
