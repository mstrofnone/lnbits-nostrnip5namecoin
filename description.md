# Nostr NIP-05 (Namecoin)

Sell NIP-05 identities backed by Namecoin (`.bit`) names from your LNbits
instance. The chain-native sibling of `lnbits/nostrnip5`.

Identities are written on-chain via a local `namecoind` JSON-RPC endpoint;
buyers pay in Lightning. Compatible resolvers (NDK, rust-nostr,
applesauce, njump, Amethyst) verify them without any DNS / CA
infrastructure.

## Why

- Sovereign identity: chain trust, not CA trust.
- No `.well-known/nostr.json` proxy to maintain.
- Same `name@domain` UX as standard NIP-05, just `domain` is `.bit`.

## Setup

1. Run `namecoind` reachable from LNbits.
2. Install this extension.
3. Enter your RPC credentials in extension settings.
4. Register your base name (you must already own it on-chain).
5. Set a price per year.
6. Share your signup endpoint, or call the HTTP API.

## How issuance works

Per issuance:

1. Buyer requests `local_part` for an existing base name.
2. Extension fetches the current on-chain value, checks the local-part
   isn't already taken, mints an invoice.
3. On payment the identity moves to `pending_publish`.
4. Operator (or the auto-publish worker) batches pending issuances into a
   single `name_update` and broadcasts.
5. Identity flips to `active` once the tx is in a block.

## Status

`v0.1.0` — minimum-viable issuance pipeline. No `import`-chain overflow
handling, no on-chain registration workflow, no LN-address pinning yet.
See README for the v0.2 roadmap.
