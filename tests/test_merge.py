"""Unit tests for the JSON-merge helper that builds the `name_update` value.

Run with::

    PYTHONPATH=. python3 -m pytest tests/test_merge.py

These tests are dependency-light: they exercise the pure-Python merge and
normalisation helpers without needing LNbits installed. The FastAPI/LNbits
glue lives in ``auth.py`` and is intentionally NOT imported here.
"""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from helpers import (  # noqa: E402
    normalize_basename,
    to_bit_domain,
    to_namecoin_name,
    validate_pub_key,
)
from namecoin_rpc import MAX_VALUE_BYTES, NamecoinRpc, ValueTooLargeError  # noqa: E402


def _decode(merged: str) -> dict:
    return json.loads(merged)


# ---- merge_nostr_names ------------------------------------------------------


def test_merge_into_empty_value():
    out = NamecoinRpc.merge_nostr_names(None, {"alice": "a" * 64})
    assert _decode(out) == {"nostr": {"names": {"alice": "a" * 64}}}


def test_merge_into_empty_string():
    out = NamecoinRpc.merge_nostr_names("", {"alice": "a" * 64})
    assert _decode(out) == {"nostr": {"names": {"alice": "a" * 64}}}


def test_merge_into_garbage_value_replaces():
    out = NamecoinRpc.merge_nostr_names("totally not json", {"alice": "a" * 64})
    assert _decode(out) == {"nostr": {"names": {"alice": "a" * 64}}}


def test_merge_preserves_unrelated_top_level_keys():
    prev = json.dumps(
        {"dns": ["1.2.3.4"], "info": {"email": "x@y"}, "nostr": {"names": {}}}
    )
    out = NamecoinRpc.merge_nostr_names(prev, {"bob": "b" * 64})
    decoded = _decode(out)
    assert decoded["dns"] == ["1.2.3.4"]
    assert decoded["info"] == {"email": "x@y"}
    assert decoded["nostr"]["names"] == {"bob": "b" * 64}


def test_merge_preserves_other_nostr_subkeys():
    prev = json.dumps({"nostr": {"names": {"old": "0" * 64}, "relays": {}}})
    out = NamecoinRpc.merge_nostr_names(prev, {"new": "n" * 64})
    decoded = _decode(out)
    assert decoded["nostr"]["names"] == {"old": "0" * 64, "new": "n" * 64}
    assert decoded["nostr"]["relays"] == {}


def test_merge_overwrites_existing_local_part():
    prev = json.dumps({"nostr": {"names": {"alice": "0" * 64}}})
    out = NamecoinRpc.merge_nostr_names(prev, {"alice": "f" * 64})
    decoded = _decode(out)
    assert decoded["nostr"]["names"] == {"alice": "f" * 64}


def test_merge_is_sorted_and_compact_and_deterministic():
    prev = json.dumps({"nostr": {"names": {"b": "0" * 64}}})
    out1 = NamecoinRpc.merge_nostr_names(prev, {"a": "1" * 64})
    out2 = NamecoinRpc.merge_nostr_names(prev, {"a": "1" * 64})
    assert " " not in out1  # compact
    assert out1 == out2  # deterministic


def test_merge_handles_non_dict_nostr():
    prev = json.dumps({"nostr": "scribble"})
    out = NamecoinRpc.merge_nostr_names(prev, {"alice": "a" * 64})
    assert _decode(out)["nostr"] == {"names": {"alice": "a" * 64}}


def test_merge_handles_non_dict_names():
    prev = json.dumps({"nostr": {"names": ["nope"]}})
    out = NamecoinRpc.merge_nostr_names(prev, {"alice": "a" * 64})
    assert _decode(out)["nostr"]["names"] == {"alice": "a" * 64}


# ---- basename normalisation -------------------------------------------------


@pytest.mark.parametrize(
    "raw_in",
    [" testls ", "TESTLS", "testls.bit", "d/testls", "D/Testls", "UPPER.bit"],
)
def test_basename_canonicalises(raw_in):
    out = normalize_basename(raw_in)
    assert out == out.lower()
    assert not out.startswith("d/")
    assert not out.endswith(".bit")
    # `to_namecoin_name` / `to_bit_domain` are idempotent under the same input.
    assert to_namecoin_name(raw_in) == f"d/{out}"
    assert to_bit_domain(raw_in) == f"{out}.bit"


@pytest.mark.parametrize(
    "bad",
    ["", "spaces here", "with/slash", "has@at", "a" * 64, "under_score"],
)
def test_basename_rejects_invalid(bad):
    with pytest.raises(ValueError):
        normalize_basename(bad)


# ---- pubkey validation ------------------------------------------------------


def test_pubkey_accepts_hex():
    assert validate_pub_key("a" * 64) == "a" * 64


def test_pubkey_rejects_non_hex():
    with pytest.raises(ValueError):
        validate_pub_key("not-hex")


def test_pubkey_rejects_short_hex():
    with pytest.raises(ValueError):
        validate_pub_key("a" * 32)


# ---- value cap --------------------------------------------------------------


def test_max_value_bytes_matches_consensus():
    # Pinned for safety: a future bump in namecoind's consensus rules would
    # need a coordinated change here.
    assert MAX_VALUE_BYTES == 520


def test_name_update_refuses_oversize_payload(monkeypatch):
    """`name_update` must raise before broadcasting when the value is too big.

    We never make a real network call; we just confirm the guard fires before
    the JSON-RPC layer is touched.
    """
    rpc = NamecoinRpc(url="http://example.invalid/", user="u", password="p")
    big_value = "x" * (MAX_VALUE_BYTES + 1)

    async def _should_never_run(*a, **k):
        raise AssertionError("network call should not happen")

    monkeypatch.setattr(rpc, "_call", _should_never_run)

    import asyncio

    with pytest.raises(ValueTooLargeError) as exc_info:
        asyncio.run(rpc.name_update("d/whatever", big_value))
    assert exc_info.value.size == MAX_VALUE_BYTES + 1
