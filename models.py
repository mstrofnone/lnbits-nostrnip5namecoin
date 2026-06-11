from __future__ import annotations

from datetime import datetime

from lnbits.utils.exchange_rates import fiat_amount_as_satoshis
from pydantic import BaseModel, Field

from .helpers import (
    normalize_basename,
    normalize_identifier,
    to_bit_domain,
    to_namecoin_name,
    validate_pub_key,
)


# ----- Settings ----------------------------------------------------------------


class Nip5NamecoinSettings(BaseModel):
    """Per-admin settings; one row per LNbits admin user."""

    owner_id: str
    rpc_url: str = "http://127.0.0.1:8336/"
    rpc_user: str = ""
    rpc_password: str = ""
    rpc_wallet: str = ""
    auto_publish: bool = False
    auto_publish_max_fee_sats: int = 0  # 0 = always require manual publish
    publish_batch_seconds: int = 600  # batch window for queued issuances


# ----- Names (the "domains" equivalent) ---------------------------------------


class CreateNameData(BaseModel):
    """Operator registers an on-chain Namecoin name as an issuance source."""

    basename: str  # e.g. "testls" -> d/testls -> testls.bit
    currency: str  # fiat currency used to denominate prices, or "sats"
    cost: float  # cost per identity, per year
    wallet_id: str  # LNbits wallet to receive sat payments

    def validate_data(self) -> None:
        assert self.cost >= 0, "Cost must be non-negative."
        assert self.currency, "Currency required."
        self.basename = normalize_basename(self.basename)


class Name(BaseModel):
    """An on-chain Namecoin name the operator has registered as a source."""

    id: str
    wallet: str
    basename: str  # normalised, e.g. "testls"
    currency: str
    cost: float
    time: datetime = Field(default_factory=datetime.utcnow)

    @property
    def namecoin_name(self) -> str:
        return to_namecoin_name(self.basename)

    @property
    def bit_domain(self) -> str:
        return to_bit_domain(self.basename)


class PublicName(BaseModel):
    """Subset of ``Name`` returned by public endpoints (no wallet exposure)."""

    id: str
    basename: str
    currency: str
    cost: float


# ----- Identities (the "addresses" equivalent) -------------------------------


class CreateIdentityData(BaseModel):
    name_id: str
    local_part: str
    pubkey: str
    years: int = 1
    create_invoice: bool = True

    def validate_data(self) -> None:
        assert self.years >= 1, "Years must be >= 1."
        assert self.years <= 10, "Years must be <= 10."
        self.local_part = normalize_identifier(self.local_part)
        self.pubkey = validate_pub_key(self.pubkey)


class IdentityStatus(str):
    PENDING_PAYMENT = "pending_payment"
    PENDING_PUBLISH = "pending_publish"
    PUBLISHING = "publishing"
    ACTIVE = "active"
    FAILED = "failed"


class Identity(BaseModel):
    id: str
    name_id: str
    local_part: str
    pubkey: str
    years: int
    status: str = IdentityStatus.PENDING_PAYMENT
    txid: str = ""
    invoice_payment_hash: str = ""
    invoice_amount_sats: int = 0
    error_message: str = ""
    owner_id: str = ""
    time: datetime = Field(default_factory=datetime.utcnow)

    @property
    def handle(self) -> str:
        # Display-only; the actual resolver uses local_part + basename.
        return f"{self.local_part}@<basename>.bit"


class IdentityAvailability(BaseModel):
    name_id: str
    local_part: str
    available: bool
    reason: str = ""
    price_sats: int = 0
    price_formatted: str = ""


# ----- Quotes ----------------------------------------------------------------


class PriceQuote(BaseModel):
    currency: str
    cost_per_year: float
    years: int

    async def total_sats(self) -> int:
        amount = self.cost_per_year * self.years
        if amount <= 0:
            return 0
        if self.currency == "sats":
            return int(amount)
        return int(await fiat_amount_as_satoshis(amount, self.currency))
