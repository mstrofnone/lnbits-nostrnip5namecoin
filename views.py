from http import HTTPStatus

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse
from lnbits.core.models import User
from lnbits.decorators import check_user_exists
from lnbits.helpers import template_renderer

from .crud import get_name

nostrnip5namecoin_generic_router: APIRouter = APIRouter()


def _renderer():
    return template_renderer(["nostrnip5namecoin/templates"])


@nostrnip5namecoin_generic_router.get("/", response_class=HTMLResponse)
async def index(request: Request, user: User = Depends(check_user_exists)):
    return _renderer().TemplateResponse(
        "nostrnip5namecoin/index.html",
        {"request": request, "user": user.json()},
    )


@nostrnip5namecoin_generic_router.get(
    "/name/{name_id}", response_class=HTMLResponse
)
async def name_details(
    request: Request, name_id: str, user: User = Depends(check_user_exists)
):
    name = await get_name(name_id)
    if not name:
        raise HTTPException(HTTPStatus.NOT_FOUND, "Name does not exist.")
    return _renderer().TemplateResponse(
        "nostrnip5namecoin/name.html",
        {"request": request, "name": name.json(), "user": user.json()},
    )
