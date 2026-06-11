"""Business logic: pricing, availability, invoice issuance, on-chain publish."""

from __future__ import annotations

from loguru import logger

from .crud import (
    create_identity,
    get_active_identity,
    get_identities_pending_publish,
    get_identity,
    get_name,
    get_settings,
    update_identity,
)
from .helpers import owner_id_from_user_id, to_namecoin_name
from .models import (
    CreateIdentityData,
    Identity,
    IdentityAvailability,
    IdentityStatus,
    Name,
    PriceQuote,
)
from .namecoin_rpc import (
    MAX_VALUE_BYTES,
    NameInfo,
    NamecoinRpc,
    NamecoinRpcError,
    ValueTooLargeError,
)


async def get_rpc_for_owner(owner_id: str) -> NamecoinRpc:
    settings = await get_settings(owner_id)
    if not settings or not settings.rpc_user or not settings.rpc_password:
        raise RuntimeError(
            "Namecoin RPC is not configured. Set rpc_user/rpc_password "
            "in the extension settings."
        )
    return NamecoinRpc(
        url=settings.rpc_url,
        user=settings.rpc_user,
        password=settings.rpc_password,
        wallet=settings.rpc_wallet or None,
    )


async def quote_price(name: Name, years: int) -> PriceQuote:
    return PriceQuote(currency=name.currency, cost_per_year=name.cost, years=years)


async def check_identity_availability(
    name: Name,
    local_part: str,
    years: int,
    *,
    owner_user_id: str | None = None,
) -> IdentityAvailability:
    """Return whether ``local_part`` is takeable on ``name``.

    Performs the cheap local check first (DB conflict) before the network
    check against namecoind so an obviously-taken handle never spends a
    round-trip.
    """
    quote = await quote_price(name, years)
    price_sats = await quote.total_sats()

    existing = await get_active_identity(name.id, local_part)
    if existing:
        return IdentityAvailability(
            name_id=name.id,
            local_part=local_part,
            available=False,
            reason="Local-part already issued by this operator.",
            price_sats=price_sats,
            price_formatted=str(price_sats),
        )

    # On-chain check: is the local_part already present in nostr.names?
    if owner_user_id:
        try:
            rpc = await get_rpc_for_owner(owner_id_from_user_id(owner_user_id))
            info = await rpc.name_show(name.namecoin_name)
            if info and _on_chain_has_local_part(info, local_part):
                return IdentityAvailability(
                    name_id=name.id,
                    local_part=local_part,
                    available=False,
                    reason="Local-part already present in on-chain nostr.names.",
                    price_sats=price_sats,
                    price_formatted=str(price_sats),
                )
        except (RuntimeError, NamecoinRpcError) as exc:
            # Don't block availability on RPC outage; flag in reason.
            logger.warning(f"RPC availability check failed: {exc}")

    return IdentityAvailability(
        name_id=name.id,
        local_part=local_part,
        available=True,
        price_sats=price_sats,
        price_formatted=str(price_sats),
    )


def _on_chain_has_local_part(info: NameInfo, local_part: str) -> bool:
    from json import loads

    try:
        doc = loads(info.value) if info.value else {}
    except ValueError:
        return False
    if not isinstance(doc, dict):
        return False
    names = (doc.get("nostr") or {}).get("names") or {}
    return isinstance(names, dict) and local_part.lower() in {
        str(k).lower() for k in names.keys()
    }


async def issue_identity(
    name: Name,
    data: CreateIdentityData,
    *,
    requesting_user_id: str | None = None,
) -> Identity:
    """Stage a new identity issuance.

    The caller is expected to have validated availability and (if needed)
    minted an invoice via the LNbits payments machinery. Newly created
    identities start in ``pending_payment`` and flip to ``pending_publish``
    once payment is confirmed (see ``tasks.py``).
    """
    data.validate_data()
    owner_id = owner_id_from_user_id(requesting_user_id)
    identity = await create_identity(data, owner_id=owner_id)
    logger.info(
        f"Staged identity '{identity.local_part}@{name.basename}.bit' "
        f"(id={identity.id}, status={identity.status})."
    )
    return identity


async def mark_identity_paid(identity: Identity) -> Identity:
    identity.status = IdentityStatus.PENDING_PUBLISH
    return await update_identity(identity)


async def publish_pending_for_name(name_id: str, owner_user_id: str) -> dict:
    """Batch-publish all ``pending_publish`` identities for one name.

    Returns ``{"txid": "...", "count": N}`` on success or
    ``{"error": "..."}`` on failure. All affected identities are advanced or
    flagged.
    """
    name = await get_name(name_id)
    if not name:
        return {"error": "name not found"}

    pending = await get_identities_pending_publish(name_id)
    if not pending:
        return {"count": 0}

    rpc = await get_rpc_for_owner(owner_id_from_user_id(owner_user_id))

    # Fetch current on-chain value to preserve other entries.
    info = await rpc.name_show(name.namecoin_name)
    prev_value = info.value if info else None

    new_entries = {ident.local_part: ident.pubkey for ident in pending}
    merged = NamecoinRpc.merge_nostr_names(prev_value, new_entries)

    # Refuse cap violations BEFORE flipping to PUBLISHING so the operator can
    # remediate (drop entries, migrate to import-chain) without leaving
    # identities in an awkward in-flight state.
    size = len(merged.encode("utf-8"))
    if size > MAX_VALUE_BYTES:
        msg = (
            f"Merged payload is {size} bytes; on-chain cap is "
            f"{MAX_VALUE_BYTES}. Migrate to a Namecoin `import` chain "
            "or split issuances across multiple base names."
        )
        for ident in pending:
            ident.error_message = msg
            await update_identity(ident)
        return {"error": msg, "value_bytes": size}

    # Flip to PUBLISHING before broadcasting so a daemon-side retry doesn't
    # produce duplicate txs while we wait.
    for ident in pending:
        ident.status = IdentityStatus.PUBLISHING
        await update_identity(ident)

    try:
        txid = await rpc.name_update(name.namecoin_name, merged)
    except (NamecoinRpcError, ValueTooLargeError) as exc:
        for ident in pending:
            ident.status = IdentityStatus.PENDING_PUBLISH
            ident.error_message = str(exc)
            await update_identity(ident)
        return {"error": str(exc)}

    for ident in pending:
        ident.status = IdentityStatus.ACTIVE
        ident.txid = txid
        ident.error_message = ""
        await update_identity(ident)

    return {"txid": txid, "count": len(pending)}


__all__ = [
    "check_identity_availability",
    "get_rpc_for_owner",
    "issue_identity",
    "mark_identity_paid",
    "publish_pending_for_name",
    "quote_price",
]


async def get_identity_by_id(identity_id: str) -> Identity | None:
    return await get_identity(identity_id)
