"""HTTP API for the nostrnip5namecoin extension.

Mirrors the route shape of ``lnbits/nostrnip5/views_api.py`` so an operator
familiar with that extension can navigate this one immediately. We keep the
v0.1 surface deliberately small:

- ``GET /api/v1/names`` — list operator's registered Namecoin names
- ``POST /api/v1/names`` — register a new Namecoin name as an issuance source
- ``DELETE /api/v1/names/{name_id}`` — stop offering issuance for a name
- ``GET /api/v1/names/{name_id}/availability`` — pricing + availability check
- ``POST /api/v1/names/{name_id}/identities`` — stage a new identity
  (returns invoice if ``create_invoice=true``)
- ``GET /api/v1/identities/{identity_id}`` — status / txid
- ``POST /api/v1/names/{name_id}/publish`` — flush pending issuances on-chain
- ``GET /api/v1/names/{name_id}/onchain`` — current on-chain ``name_show``
- ``GET/PUT /api/v1/settings`` — admin RPC config
"""

from __future__ import annotations

from http import HTTPStatus

from fastapi import APIRouter, Depends, HTTPException
from lnbits.core.crud import get_user
from lnbits.core.models import WalletTypeInfo
from lnbits.core.services import create_invoice
from lnbits.decorators import check_admin, require_admin_key, require_invoice_key

from .crud import (
    create_name,
    delete_name,
    get_identities_for_name,
    get_identity,
    get_name,
    get_names_for_wallets,
    upsert_settings,
)
from .crud import (
    get_settings as crud_get_settings,
)
from .helpers import owner_id_from_user_id
from .models import (
    CreateIdentityData,
    CreateNameData,
    Identity,
    IdentityAvailability,
    Name,
    Nip5NamecoinSettings,
)
from .services import (
    check_identity_availability,
    get_rpc_for_owner,
    issue_identity,
    publish_pending_for_name,
    quote_price,
)

nostrnip5namecoin_api_router: APIRouter = APIRouter()


# ---- names ------------------------------------------------------------------


@nostrnip5namecoin_api_router.get("/api/v1/names")
async def api_list_names(
    key_info: WalletTypeInfo = Depends(require_invoice_key),
) -> list[Name]:
    user = await get_user(key_info.wallet.user)  # type: ignore[arg-type]
    wallet_ids = user.wallet_ids if user else [key_info.wallet.id]
    return await get_names_for_wallets(wallet_ids)


@nostrnip5namecoin_api_router.post(
    "/api/v1/names", status_code=HTTPStatus.CREATED
)
async def api_create_name(
    data: CreateNameData,
    key_info: WalletTypeInfo = Depends(require_admin_key),
) -> Name:
    data.wallet_id = key_info.wallet.id
    data.validate_data()
    return await create_name(key_info.wallet.id, data)


@nostrnip5namecoin_api_router.delete("/api/v1/names/{name_id}")
async def api_delete_name(
    name_id: str,
    key_info: WalletTypeInfo = Depends(require_admin_key),
) -> dict:
    name = await get_name(name_id)
    if not name or name.wallet != key_info.wallet.id:
        raise HTTPException(HTTPStatus.NOT_FOUND, "Name not found.")
    await delete_name(name_id)
    return {"deleted": name_id}


@nostrnip5namecoin_api_router.get("/api/v1/names/{name_id}/availability")
async def api_availability(
    name_id: str,
    local_part: str,
    years: int = 1,
    key_info: WalletTypeInfo = Depends(require_invoice_key),
) -> IdentityAvailability:
    name = await get_name(name_id)
    if not name:
        raise HTTPException(HTTPStatus.NOT_FOUND, "Name not found.")
    return await check_identity_availability(
        name,
        local_part,
        years,
        owner_user_id=key_info.wallet.user,
    )


# ---- identities -------------------------------------------------------------


@nostrnip5namecoin_api_router.post(
    "/api/v1/names/{name_id}/identities", status_code=HTTPStatus.CREATED
)
async def api_create_identity(
    name_id: str,
    data: CreateIdentityData,
    key_info: WalletTypeInfo = Depends(require_invoice_key),
) -> dict:
    name = await get_name(name_id)
    if not name:
        raise HTTPException(HTTPStatus.NOT_FOUND, "Name not found.")
    data.name_id = name_id
    data.validate_data()

    availability = await check_identity_availability(
        name, data.local_part, data.years, owner_user_id=key_info.wallet.user
    )
    if not availability.available:
        raise HTTPException(HTTPStatus.CONFLICT, availability.reason)

    identity = await issue_identity(
        name, data, requesting_user_id=key_info.wallet.user
    )

    if not data.create_invoice:
        return {"identity": identity}

    quote = await quote_price(name, data.years)
    sats = await quote.total_sats()
    payment = await create_invoice(
        wallet_id=name.wallet,
        amount=sats,
        memo=f"NIP-05 .bit: {data.local_part}@{name.basename}.bit ({data.years}y)",
        extra={
            "tag": "nostrnip5namecoin",
            "identity_id": identity.id,
            "name_id": name_id,
        },
    )
    identity.invoice_payment_hash = payment.payment_hash
    identity.invoice_amount_sats = sats
    from .crud import update_identity

    await update_identity(identity)

    return {
        "identity": identity,
        "payment_hash": payment.payment_hash,
        "payment_request": payment.bolt11,
        "amount_sats": sats,
    }


@nostrnip5namecoin_api_router.get("/api/v1/identities/{identity_id}")
async def api_get_identity(
    identity_id: str,
    key_info: WalletTypeInfo = Depends(require_invoice_key),
) -> Identity:
    identity = await get_identity(identity_id)
    if not identity:
        raise HTTPException(HTTPStatus.NOT_FOUND, "Identity not found.")
    return identity


@nostrnip5namecoin_api_router.get("/api/v1/names/{name_id}/identities")
async def api_list_identities_for_name(
    name_id: str,
    key_info: WalletTypeInfo = Depends(require_invoice_key),
) -> list[Identity]:
    name = await get_name(name_id)
    if not name or name.wallet != key_info.wallet.id:
        raise HTTPException(HTTPStatus.NOT_FOUND, "Name not found.")
    return await get_identities_for_name(name_id)


# ---- publish ----------------------------------------------------------------


@nostrnip5namecoin_api_router.post("/api/v1/names/{name_id}/publish")
async def api_publish(
    name_id: str,
    key_info: WalletTypeInfo = Depends(require_admin_key),
) -> dict:
    name = await get_name(name_id)
    if not name or name.wallet != key_info.wallet.id:
        raise HTTPException(HTTPStatus.NOT_FOUND, "Name not found.")
    result = await publish_pending_for_name(name_id, key_info.wallet.user)
    if "error" in result:
        raise HTTPException(HTTPStatus.BAD_GATEWAY, result["error"])
    return result


@nostrnip5namecoin_api_router.get("/api/v1/names/{name_id}/onchain")
async def api_name_show(
    name_id: str,
    key_info: WalletTypeInfo = Depends(require_invoice_key),
) -> dict:
    name = await get_name(name_id)
    if not name or name.wallet != key_info.wallet.id:
        raise HTTPException(HTTPStatus.NOT_FOUND, "Name not found.")
    rpc = await get_rpc_for_owner(owner_id_from_user_id(key_info.wallet.user))
    info = await rpc.name_show(name.namecoin_name)
    return {"name": name.namecoin_name, "info": info.dict() if info else None}


# ---- settings ---------------------------------------------------------------


@nostrnip5namecoin_api_router.get(
    "/api/v1/settings", dependencies=[Depends(check_admin)]
)
async def api_get_settings(
    key_info: WalletTypeInfo = Depends(require_invoice_key),
) -> Nip5NamecoinSettings:
    owner_id = owner_id_from_user_id(key_info.wallet.user)
    s = await crud_get_settings(owner_id)
    if not s:
        s = Nip5NamecoinSettings(owner_id=owner_id)
    # Never echo the password back. Caller can detect "set" via the empty string.
    return s.copy(update={"rpc_password": "***" if s.rpc_password else ""})


@nostrnip5namecoin_api_router.put(
    "/api/v1/settings", dependencies=[Depends(check_admin)]
)
async def api_update_settings(
    data: Nip5NamecoinSettings,
    key_info: WalletTypeInfo = Depends(require_admin_key),
) -> dict:
    owner_id = owner_id_from_user_id(key_info.wallet.user)
    data.owner_id = owner_id
    # Preserve the existing password if caller submits the masked placeholder.
    if data.rpc_password in ("", "***"):
        existing = await crud_get_settings(owner_id)
        data.rpc_password = existing.rpc_password if existing else ""
    await upsert_settings(data)
    return {"ok": True}
