"""FastAPI/LNbits-dependent auth helpers, kept out of `helpers.py` so that
the pure helpers module remains import-safe for unit tests that don't have
LNbits installed.
"""

from __future__ import annotations

from http import HTTPStatus
from typing import Annotated

from fastapi import Depends, HTTPException
from lnbits.decorators import optional_user_id


async def check_user_id(user_id: Annotated[str, Depends(optional_user_id)]) -> str:
    if not user_id:
        raise HTTPException(HTTPStatus.UNAUTHORIZED)
    return user_id
