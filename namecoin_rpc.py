"""Thin async wrapper around the Namecoin Core JSON-RPC interface.

Only the calls we actually need are implemented. The aim is to keep the
surface area small and stay future-proof against namecoind RPC drift.

All calls take a fresh ``httpx.AsyncClient`` and use HTTP basic auth.

The expected operator setup is the standard Namecoin Core daemon, e.g.
``namecoind -daemon`` with credentials in ``namecoin.conf``. The extension
talks to it from the same host by default. See ``DEPLOY.md``.
"""

from __future__ import annotations

import json
import secrets
from typing import Any

import httpx
from pydantic import BaseModel, Field


# Namecoin Core consensus cap on the bytes of a single name value.
# Defined in src/script/names.cpp (MAX_VALUE_LENGTH = 520).
MAX_VALUE_BYTES = 520


class NamecoinRpcError(Exception):
    """Raised when namecoind returns a JSON-RPC error."""

    def __init__(self, code: int, message: str):
        super().__init__(f"namecoind error {code}: {message}")
        self.code = code
        self.message = message


class ValueTooLargeError(Exception):
    """Raised when a name_update payload would exceed the on-chain cap.

    The extension MUST detect this before broadcasting because namecoind will
    reject the transaction. The intended remediation is for the operator to
    move overflow identities into a child name linked via the standard
    Namecoin ``import`` chain (e.g. ``d/example`` -> ``dd/example/nostr``).
    Import-chain support is planned for v0.2; v0.1 surfaces this error.
    """

    def __init__(self, size: int):
        super().__init__(
            f"Merged value is {size} bytes; on-chain cap is "
            f"{MAX_VALUE_BYTES}. Refusing to broadcast."
        )
        self.size = size


class NameInfo(BaseModel):
    """Subset of the ``name_show`` / ``name_history`` response we care about."""

    name: str
    value: str
    txid: str = ""
    address: str = ""
    height: int = 0
    expires_in: int = Field(0, alias="expires_in")
    expired: bool = False
    ismine: bool = False

    class Config:
        populate_by_name = True


class NamecoinRpc:
    """Minimal async JSON-RPC client.

    Parameters
    ----------
    url:
        Full base URL of the namecoind RPC endpoint, e.g.
        ``http://127.0.0.1:8336/`` for mainnet.
    user, password:
        ``rpcuser`` / ``rpcpassword`` from ``namecoin.conf``.
    wallet:
        Optional wallet name. When provided, calls are routed through the
        ``/wallet/<name>`` endpoint so wallet-scoped calls land on the right
        wallet without changing the daemon's loaded-default.
    timeout_s:
        Per-call HTTP timeout in seconds.
    """

    def __init__(
        self,
        url: str,
        user: str,
        password: str,
        wallet: str | None = None,
        timeout_s: float = 30.0,
    ) -> None:
        self._base_url = url.rstrip("/")
        self._auth = (user, password)
        self._wallet = wallet
        self._timeout = timeout_s

    @property
    def _endpoint(self) -> str:
        if self._wallet:
            return f"{self._base_url}/wallet/{self._wallet}"
        return self._base_url

    async def _call(self, method: str, params: list[Any] | None = None) -> Any:
        payload = {
            "jsonrpc": "1.0",
            "id": secrets.token_hex(4),
            "method": method,
            "params": params or [],
        }
        async with httpx.AsyncClient(timeout=self._timeout) as client:
            resp = await client.post(
                self._endpoint,
                content=json.dumps(payload),
                auth=self._auth,
                headers={"Content-Type": "application/json"},
            )
        # namecoind returns HTTP 500 with JSON body on RPC errors; honour both.
        if resp.status_code not in (200, 500):
            resp.raise_for_status()
        body = resp.json()
        if body.get("error"):
            err = body["error"]
            raise NamecoinRpcError(int(err.get("code", -1)), str(err.get("message")))
        return body.get("result")

    # ----- read-only --------------------------------------------------------

    async def getblockchaininfo(self) -> dict[str, Any]:
        return await self._call("getblockchaininfo")

    async def name_show(self, name: str) -> NameInfo | None:
        """Return the current on-chain value for ``name``.

        Returns ``None`` when the name does not exist (RPC code -4).
        """
        try:
            raw = await self._call("name_show", [name])
        except NamecoinRpcError as exc:
            if exc.code == -4:
                return None
            raise
        return NameInfo(**raw)

    async def name_pending(self, name: str | None = None) -> list[dict[str, Any]]:
        params = [name] if name else []
        return await self._call("name_pending", params) or []

    # ----- write ------------------------------------------------------------

    async def name_update(self, name: str, value: str) -> str:
        """Broadcast a ``name_update`` and return the txid.

        Costs one tx fee + the on-chain network fee. The new value replaces the
        previous value entirely, so callers MUST pass the full merged JSON.

        Raises :class:`ValueTooLargeError` if ``value`` would exceed the
        consensus cap of :data:`MAX_VALUE_BYTES`.
        """
        size = len(value.encode("utf-8"))
        if size > MAX_VALUE_BYTES:
            raise ValueTooLargeError(size)
        return await self._call("name_update", [name, value])

    async def name_new(self, name: str) -> list[str]:
        """First step of a 2-phase registration. Returns ``[txid, rand]``."""
        return await self._call("name_new", [name])

    async def name_firstupdate(
        self, name: str, rand: str, txid: str, value: str
    ) -> str:
        return await self._call("name_firstupdate", [name, rand, txid, value])

    # ----- helpers ----------------------------------------------------------

    @staticmethod
    def merge_nostr_names(
        previous_value_json: str | None,
        new_entries: dict[str, str],
    ) -> str:
        """Merge ``new_entries`` into the ``nostr.names`` map of the on-chain JSON.

        ``previous_value_json`` is the raw value returned by ``name_show``. We
        parse it leniently: a missing or non-JSON value is treated as an empty
        object. Returns the merged JSON string ready for ``name_update``.

        Following NIP-05-NMC and the Amethyst / NDK / rust-nostr resolvers,
        identities live under::

            { "nostr": { "names": { "<local>": "<hex-pubkey>" } } }

        We preserve any other top-level keys (DNS, srv, info, etc.) so a name
        already used for things other than Nostr identity stays intact.
        """
        try:
            doc = json.loads(previous_value_json) if previous_value_json else {}
            if not isinstance(doc, dict):
                doc = {}
        except (TypeError, ValueError):
            doc = {}

        nostr = doc.get("nostr")
        if not isinstance(nostr, dict):
            nostr = {}
        names = nostr.get("names")
        if not isinstance(names, dict):
            names = {}

        names.update(new_entries)
        nostr["names"] = names
        doc["nostr"] = nostr
        return json.dumps(doc, separators=(",", ":"), sort_keys=True)
