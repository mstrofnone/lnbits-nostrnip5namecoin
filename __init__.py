import asyncio

from fastapi import APIRouter
from loguru import logger

from .crud import db
from .tasks import wait_for_paid_invoices
from .views import nostrnip5namecoin_generic_router
from .views_api import nostrnip5namecoin_api_router

nostrnip5namecoin_static_files = [
    {
        "path": "/nostrnip5namecoin/static",
        "name": "nostrnip5namecoin_static",
    }
]

nostrnip5namecoin_ext: APIRouter = APIRouter(
    prefix="/nostrnip5namecoin", tags=["nostrnip5namecoin"]
)
nostrnip5namecoin_ext.include_router(nostrnip5namecoin_generic_router)
nostrnip5namecoin_ext.include_router(nostrnip5namecoin_api_router)

scheduled_tasks: list[asyncio.Task] = []


def nostrnip5namecoin_stop():
    for task in scheduled_tasks:
        try:
            task.cancel()
        except Exception as ex:
            logger.warning(ex)


def nostrnip5namecoin_start():
    from lnbits.tasks import create_permanent_unique_task

    task = create_permanent_unique_task(
        "ext_nostrnip5namecoin", wait_for_paid_invoices
    )
    scheduled_tasks.append(task)


__all__ = [
    "db",
    "nostrnip5namecoin_ext",
    "nostrnip5namecoin_start",
    "nostrnip5namecoin_static_files",
    "nostrnip5namecoin_stop",
]
