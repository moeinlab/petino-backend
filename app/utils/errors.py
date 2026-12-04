from typing import NoReturn
from fastapi import HTTPException


def fail(status_code: int, code: str) -> NoReturn:
    raise HTTPException(
        status_code=status_code,
        detail={"detail": code, "code": code},
    )
