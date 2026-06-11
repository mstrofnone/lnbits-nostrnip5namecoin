# lnbits-nostrnip5namecoin

> Sell NIP-05 identities on Namecoin (`.bit`) names from your LNbits instance.
> No DNS. No CA. Just chain.

This is an LNbits extension that lets an operator who owns a Namecoin name
(e.g. `d/example` → `example.bit`) sell `alice@example.bit` style NIP-05
identities, paid in Lightning sats, and write them on-chain via a local
`namecoind` JSON-RPC endpoint.

It is the issuance side of the same protocol layer that the
[NIP-05-Namecoin draft][nip] specifies on the resolver side. Compatible NIP-05
clients with Namecoin support — [NDK][ndk-pr], [rust-nostr][rust-pr],
[applesauce][app-pr], [njump][nj-pr], and Amethyst — will resolve identities
issued through this extension without any DNS / CA infrastructure.

[nip]: https://github.com/nostr-protocol/nips/pull/2349
[ndk-pr]: https://github.com/nostr-dev-kit/ndk/pull/391
[rust-pr]: https://github.com/rust-nostr/nostr/pull/1367
[app-pr]: https://github.com/hzrd149/applesauce/pull/79
[nj-pr]: https://github.com/fiatjaf/njump/pull/161

## Architecture

Mirrors [`lnbits/nostrnip5`][nip5] one-for-one, with the DNS proxy replaced by
a Namecoin RPC writer:

[nip5]: https://github.com/lnbits/nostrnip5

| `lnbits/nostrnip5` (DNS)                          | This extension (Namecoin)                |
| ------------------------------------------------- | ---------------------------------------- |
| Operator owns `example.com`                       | Operator owns `d/example` (`example.bit`)|
| Proxies `/.well-known/nostr.json` to LNbits       | Writes `nostr.names.<user>` into `d/example` via `name_update` |
| Buyer gets `alice@example.com`                    | Buyer gets `alice@example.bit`           |
| Resolver: any NIP-05 client over HTTPS            | Resolver: any NIP-05-Namecoin client     |
| Trust root: TLS + DNS                             | Trust root: Namecoin chain               |

### Why a separate extension, not a fork

`lnbits/nostrnip5` is purpose-built around the DNS model. Patching a
Namecoin code path into it would either smuggle a second trust root into a
DNS-only extension, or push chain custody concerns into an extension never
designed to hold them. Cleaner: leave it alone, ship a sibling.

## Status

`v0.1.0` — minimum-viable issuance pipeline. **Draft. Not registered yet.**

What works:

- Operator registers an existing Namecoin base name (e.g. `d/testls`).
- Buyer is quoted in fiat/sats, pays a Lightning invoice.
- On payment, the identity moves to `pending_publish`.
- Operator clicks "Publish" → extension reads the current on-chain value,
  merges new entries into `nostr.names`, and broadcasts a `name_update`.
- Identities flip to `active` once the tx lands.

What is intentionally out of scope for v0.1:

- **Namecoin `import` chains.** The on-chain value cap is 520 bytes. For
  long-lived names with DNS/Tor records, the headroom for identities is
  small. The extension refuses to broadcast oversize payloads with a clear
  error; v0.2 will write overflow into a child name and link it via an
  `import` entry (the same mechanism ifa-0001 / Tier-A NIP-05 PRs already
  consume on the resolver side).
- **Custom signers / cold storage.** v0.1 assumes a hot wallet inside
  `namecoind`. v0.2 will support a signing-aware flow (build the tx,
  hand it to the operator to sign elsewhere).
- **Name registration UI.** Operators must already own the base name.
  Registering new names is a separate workflow (`name_new` → wait 12
  blocks → `name_firstupdate`) with its own UX risk.
- **Renewal monitor.** Namecoin names expire after ~36 000 blocks
  (~250 days). v0.2 will alert the operator before expiry. v0.1 leaves
  the renewal cron up to the operator.
- **LUD16 / Lightning Address pinning.** Easy to add: pin
  `{"lud16": "alice@example.bit"}` into the same JSON value at issuance.
  Will land in v0.2.

## Operator deploy

See `DEPLOY.md` for the full walk-through. TL;DR:

1. Run `namecoind` somewhere LNbits can reach (typically the same host).
2. Install this extension into LNbits.
3. Open the extension admin page → fill in RPC URL / user / password /
   wallet name.
4. Register your base name (`testls` for `testls.bit`) with a price.
5. Share your signup link / hit the API.

## Buyer flow

1. `POST /nostrnip5namecoin/api/v1/names/{name_id}/availability?local_part=alice`
   → `{available, price_sats}`
2. `POST /nostrnip5namecoin/api/v1/names/{name_id}/identities` with
   `{local_part, pubkey, years, create_invoice: true}` →
   `{identity, payment_request, amount_sats}`
3. Buyer pays the invoice.
4. Operator (or scheduled task in v0.2) clicks "Publish" → tx broadcast.
5. Any NIP-05-Namecoin client resolves `alice@example.bit` to the buyer's
   pubkey. No DNS, no CA, no `well-known` file.

## Development

```sh
PYTHON=python3.12 make test         # unit tests (no LNbits required)
python3.12 scripts/smoke_rpc.py     # live RPC smoke vs local namecoind
```

The unit suite covers the pure-Python merge / normalisation / cap-guard
logic. The smoke script confirms the JSON-RPC plumbing talks to a real
daemon and reports headroom against the 520-byte cap.

## License

MIT.
