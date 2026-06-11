"""Small helpers shared across the extension.

Keep this module dependency-free of any LNbits-specific imports beyond what
is strictly needed: it is exercised by unit tests in `tests/` that should be
runnable without a live LNbits process.
"""

import re
from hashlib import sha256

from bech32 import bech32_decode, convertbits

# Namecoin name-namespace prefix used for human identities (the "d/" namespace
# is the Namecoin equivalent of a DNS domain; the "id/" namespace is the
# equivalent of a per-user identity record. This extension targets d/ because
# that is what the NIP-05 Namecoin draft (NIP-05-NMC) layers identity entries
# under).
NAMECOIN_DOMAIN_PREFIX = "d/"

# Conservative basename rules: lowercase a-z, 0-9, hyphen. Length 1..63.
# Matches the safer subset of what `namecoind name_new` will accept and what
# Amethyst / NDK / rust-nostr resolvers parse without surprises.
_BASENAME_RE = re.compile(r"^[a-z0-9-]{1,63}$")

# Local-part rules: same shape as nostrnip5 (lowercase, digits, `.`, `_`),
# but we additionally forbid `_` and `.` as standalone names because they are
# reserved by NIP-05 as the "owner" marker.
_LOCAL_PART_RE = re.compile(r"^[a-z0-9_.]+$")


def normalize_basename(basename: str) -> str:
    """Normalise a Namecoin basename.

    Accepts inputs like `testls`, `testls.bit`, `d/testls`. Returns the bare
    basename (no prefix, no TLD) lower-cased.
    """
    name = basename.strip().lower()
    if name.startswith(NAMECOIN_DOMAIN_PREFIX):
        name = name[len(NAMECOIN_DOMAIN_PREFIX) :]
    if name.endswith(".bit"):
        name = name[: -len(".bit")]
    if not _BASENAME_RE.fullmatch(name):
        raise ValueError(
            f"Invalid Namecoin basename '{basename}'. "
            "Use lowercase a-z, 0-9, hyphen; 1..63 chars."
        )
    return name


def to_namecoin_name(basename: str) -> str:
    """Return the canonical `d/<basename>` form for namecoind RPC calls."""
    return f"{NAMECOIN_DOMAIN_PREFIX}{normalize_basename(basename)}"


def to_bit_domain(basename: str) -> str:
    """Return the human `<basename>.bit` form for display + handles."""
    return f"{normalize_basename(basename)}.bit"


def normalize_identifier(identifier: str) -> str:
    """Normalise a user-supplied identifier into a NIP-05 local-part."""
    identifier = identifier.lower().split("@")[0]
    validate_local_part(identifier)
    return identifier


def validate_local_part(local_part: str) -> None:
    if local_part in ("_", "."):
        # `_` is the NIP-05 owner marker, `.` would alias the root.
        raise ValueError("Reserved identifier.")
    if not _LOCAL_PART_RE.fullmatch(local_part.lower()):
        raise ValueError(
            f"Identifier '{local_part}' not allowed. "
            "Only a-z, 0-9, `.`, `_` are allowed (case insensitive)."
        )


def validate_pub_key(pubkey: str) -> str:
    """Accept hex or npub, return 64-char lowercase hex."""
    if pubkey.startswith("npub"):
        _, data = bech32_decode(pubkey)
        if data:
            decoded = convertbits(data, 5, 8, False)
            if decoded:
                pubkey = bytes(decoded).hex()
    try:
        raw = bytes.fromhex(pubkey)
    except Exception as exc:
        raise ValueError("Pubkey must be npub or 32-byte hex.") from exc
    if len(raw) != 32:
        raise ValueError("Pubkey must be 32 bytes (64 hex chars).")
    return pubkey.lower()


def owner_id_from_user_id(user_id: str | None = None) -> str:
    return sha256((user_id or "").encode("utf-8")).hexdigest()


def format_amount(amount: float, currency: str) -> str:
    return str(int(amount)) if currency == "sats" else format(amount, ".2f")
