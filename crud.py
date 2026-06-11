from __future__ import annotations

from lnbits.db import Database
from lnbits.helpers import urlsafe_short_hash

from .models import (
    CreateIdentityData,
    CreateNameData,
    Identity,
    Name,
    Nip5NamecoinSettings,
)

db = Database("ext_nostrnip5namecoin")


# ----- names ----------------------------------------------------------------


async def create_name(wallet_id: str, data: CreateNameData) -> Name:
    name = Name(
        id=urlsafe_short_hash(),
        wallet=wallet_id,
        basename=data.basename,
        currency=data.currency,
        cost=data.cost,
    )
    await db.insert("nostrnip5namecoin.names", name)
    return name


async def get_name(name_id: str) -> Name | None:
    return await db.fetchone(
        "SELECT * FROM nostrnip5namecoin.names WHERE id = :id",
        {"id": name_id},
        Name,
    )


async def get_name_by_basename(basename: str) -> Name | None:
    return await db.fetchone(
        "SELECT * FROM nostrnip5namecoin.names WHERE basename = :basename",
        {"basename": basename.lower()},
        Name,
    )


async def get_names_for_wallets(wallet_ids: list[str]) -> list[Name]:
    if not wallet_ids:
        return []
    placeholders = ",".join([f":w{i}" for i in range(len(wallet_ids))])
    params = {f"w{i}": w for i, w in enumerate(wallet_ids)}
    return await db.fetchall(
        f"SELECT * FROM nostrnip5namecoin.names WHERE wallet IN ({placeholders}) "
        "ORDER BY time DESC",
        params,
        Name,
    )


async def delete_name(name_id: str) -> None:
    await db.execute(
        "DELETE FROM nostrnip5namecoin.names WHERE id = :id",
        {"id": name_id},
    )


# ----- identities ------------------------------------------------------------


async def create_identity(data: CreateIdentityData, owner_id: str = "") -> Identity:
    identity = Identity(
        id=urlsafe_short_hash(),
        name_id=data.name_id,
        local_part=data.local_part,
        pubkey=data.pubkey,
        years=data.years,
        owner_id=owner_id,
    )
    await db.insert("nostrnip5namecoin.identities", identity)
    return identity


async def get_identity(identity_id: str) -> Identity | None:
    return await db.fetchone(
        "SELECT * FROM nostrnip5namecoin.identities WHERE id = :id",
        {"id": identity_id},
        Identity,
    )


async def get_active_identity(name_id: str, local_part: str) -> Identity | None:
    return await db.fetchone(
        "SELECT * FROM nostrnip5namecoin.identities "
        "WHERE name_id = :name_id AND local_part = :local_part "
        "AND status = 'active'",
        {"name_id": name_id, "local_part": local_part.lower()},
        Identity,
    )


async def get_identities_for_name(name_id: str) -> list[Identity]:
    return await db.fetchall(
        "SELECT * FROM nostrnip5namecoin.identities "
        "WHERE name_id = :name_id ORDER BY time DESC",
        {"name_id": name_id},
        Identity,
    )


async def get_identities_pending_publish(name_id: str) -> list[Identity]:
    return await db.fetchall(
        "SELECT * FROM nostrnip5namecoin.identities "
        "WHERE name_id = :name_id AND status = 'pending_publish' "
        "ORDER BY time ASC",
        {"name_id": name_id},
        Identity,
    )


async def update_identity(identity: Identity) -> Identity:
    await db.update("nostrnip5namecoin.identities", identity)
    return identity


# ----- settings --------------------------------------------------------------


async def get_settings(owner_id: str) -> Nip5NamecoinSettings | None:
    return await db.fetchone(
        "SELECT * FROM nostrnip5namecoin.settings WHERE owner_id = :owner_id",
        {"owner_id": owner_id},
        Nip5NamecoinSettings,
    )


async def upsert_settings(settings: Nip5NamecoinSettings) -> Nip5NamecoinSettings:
    existing = await get_settings(settings.owner_id)
    if existing:
        await db.update("nostrnip5namecoin.settings", settings, "owner_id")
    else:
        await db.insert("nostrnip5namecoin.settings", settings)
    return settings
