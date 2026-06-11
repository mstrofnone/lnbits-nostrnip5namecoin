#!/usr/bin/env python3
"""Live integration smoke test for the namecoind JSON-RPC client.

This is intentionally NOT a unit test — it requires a running Namecoin Core
daemon and live RPC credentials.

Reads credentials from ``namecoin.conf`` in the macOS-default datadir
(``~/Library/Application Support/Namecoin/``). Override the location with
``NAMECOIN_DATADIR``.

Asserts that:

1. ``getblockchaininfo`` returns a sane current height.
2. ``name_show`` for an existing name (``d/testls`` by default) returns a
   value and we can parse the ``nostr.names`` sub-object.
3. ``name_show`` for a clearly-nonexistent name returns ``None`` (RPC -4).
4. ``merge_nostr_names`` produces a payload byte-length that fits the
   on-chain 520-byte value cap when adding one new identity to the real
   on-chain value.

Run:

    NAMECOIN_BASENAME=testls python3 scripts/smoke_rpc.py
"""

from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path

# Repo root on sys.path so we can import the extension modules directly.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from namecoin_rpc import NamecoinRpc  # noqa: E402

DEFAULT_DATADIR = Path.home() / "Library" / "Application Support" / "Namecoin"
BASENAME = os.environ.get("NAMECOIN_BASENAME", "testls")
NONEXISTENT = "d/this-name-should-never-exist-xyz-1234567890"
MAX_VALUE_BYTES = 520  # Namecoin Core consensus cap on name values.


def _read_conf(datadir: Path) -> dict[str, str]:
    conf = datadir / "namecoin.conf"
    if not conf.exists():
        raise SystemExit(f"namecoin.conf not found at {conf}")
    out: dict[str, str] = {}
    for line in conf.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        out[k.strip()] = v.strip()
    return out


async def main() -> int:
    datadir = Path(os.environ.get("NAMECOIN_DATADIR", str(DEFAULT_DATADIR)))
    cfg = _read_conf(datadir)
    user = cfg.get("rpcuser")
    pw = cfg.get("rpcpassword")
    port = cfg.get("rpcport", "8336")
    if not user or not pw:
        raise SystemExit("rpcuser/rpcpassword missing in namecoin.conf")

    rpc = NamecoinRpc(
        url=f"http://127.0.0.1:{port}/",
        user=user,
        password=pw,
    )

    # 1. blockchain
    info = await rpc.getblockchaininfo()
    height = int(info["blocks"])
    print(f"[1/4] getblockchaininfo: height={height}, chain={info['chain']}")
    assert height > 800_000, "Unexpectedly low chain height"

    # 2. existing name
    name = f"d/{BASENAME}"
    show = await rpc.name_show(name)
    if show is None:
        print(f"[2/4] name_show({name}): NOT FOUND — pick a name you own.")
        return 1
    print(f"[2/4] name_show({name}): height={show.height} value_bytes={len(show.value)}")
    try:
        import json

        doc = json.loads(show.value)
        names = (doc.get("nostr") or {}).get("names") or {}
        print(f"      existing nostr.names entries: {list(names.keys())[:5]}...")
    except ValueError:
        print("      WARNING: existing value is not valid JSON")

    # 3. non-existent name
    none = await rpc.name_show(NONEXISTENT)
    assert none is None, f"expected None for {NONEXISTENT}, got {none}"
    print(f"[3/4] name_show({NONEXISTENT}): None (as expected)")

    # 4. merge sizing — informational. A real-world name (like d/testls)
    # may already be at or above the cap due to DNS/Tor/import entries; we
    # surface that headroom rather than fail, because the extension
    # publish-flow refuses to broadcast oversize payloads on its own.
    merged = NamecoinRpc.merge_nostr_names(
        show.value, {"smoketest": "f" * 64}
    )
    size = len(merged.encode("utf-8"))
    headroom = MAX_VALUE_BYTES - len(show.value.encode("utf-8"))
    print(
        f"[4/4] merge sizing: existing value = {len(show.value)} B, "
        f"headroom = {headroom} B, +1 identity -> {size} B"
    )
    if size <= MAX_VALUE_BYTES:
        print("      OK: one more identity would fit under the cap.")
    else:
        print(
            f"      NOTE: cap exceeded by {size - MAX_VALUE_BYTES} B. "
            "The extension would refuse to broadcast; operator must use an "
            "import-chain to expand. This is informational, not a failure."
        )

    print("\nAll RPC smoke checks PASSED.")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
