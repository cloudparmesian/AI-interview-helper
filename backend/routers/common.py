from collections.abc import Callable
from typing import TypeVar

from fastapi import HTTPException
from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)


def run_ai(func: Callable[..., T], *args, **kwargs) -> dict:
    """调用 AI 函数并返回 JSON，统一处理异常。"""
    try:
        return func(*args, **kwargs).model_dump()
    except ValueError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
