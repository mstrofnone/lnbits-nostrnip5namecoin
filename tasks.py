"""Background task: react to paid invoices.

Strategy mirrors ``lnbits/nostrnip5/tasks.py``:

1. Listen for paid invoices tagged ``nostrnip5namecoin``.
2. Look up the staged identity.
3. Flip its status to ``pending_publish`` so the operator (or the optional
   auto-publish worker) can broadcast a batched ``name_update``.

Auto-publish is intentionally NOT done from this listener: writing to chain
costs fees and the operator should typically batch issuances. The admin UI
exposes an explicit "Publish pending" button per name; auto-publish can be
enabled in settings to flush each name's queue on a timer.
"""

from __future__ import annotations

import asyncio

from lnbits.core.models import Payment
from lnbits.tasks import register_invoice_listener
from loguru import logger

from .crud import get_identity
from .services import mark_identity_paid


async def wait_for_paid_invoices() -> None:
    invoice_queue: asyncio.Queue = asyncio.Queue()
    register_invoice_listener(invoice_queue, "ext_nostrnip5namecoin")
    while True:
        payment = await invoice_queue.get()
        await on_invoice_paid(payment)


async def on_invoice_paid(payment: Payment) -> None:
    if not payment.extra or payment.extra.get("tag") != "nostrnip5namecoin":
        return
    identity_id = payment.extra.get("identity_id")
    if not identity_id:
        logger.info(
            f"Paid invoice {payment.payment_hash} is missing identity_id; ignoring."
        )
        return
    identity = await get_identity(identity_id)
    if not identity:
        logger.warning(
            f"Paid invoice {payment.payment_hash} references unknown identity "
            f"{identity_id}."
        )
        return
    await mark_identity_paid(identity)
    logger.info(
        f"Identity '{identity.local_part}' moved to pending_publish after payment."
    )
