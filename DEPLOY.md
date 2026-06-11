# Deploy guide

## Prerequisites

- A running [Namecoin Core][nmc] daemon, fully synced. Mainnet RPC port is
  `8336`. The macOS default datadir is
  `~/Library/Application Support/Namecoin/`; Linux is
  `~/.namecoin/`.
- One or more Namecoin names you already own (e.g. `d/example`). v0.1 does
  not register new names for you.
- An LNbits instance you can install extensions on.

[nmc]: https://www.namecoin.org/download/

## 1. namecoind setup

Sample `namecoin.conf`:

```ini
server=1
daemon=1
listen=1
rpcuser=lnbits
rpcpassword=<long random>
rpcallowip=127.0.0.1
rpcport=8336
wallet=lnbits
```

Restart `namecoind` after editing. Confirm RPC reachability:

```sh
namecoin-cli -rpcuser=lnbits -rpcpassword=<...> getblockchaininfo
```

Make sure the wallet that holds your names is loaded (`namecoin-cli
listwallets`), and that there is a small balance for `name_update` fees
(~0.005 NMC covers many issuances).

## 2. Install the extension

Until this extension is in the public `lnbits-extensions` registry,
install it from this repo:

```sh
cd ~/lnbits/lnbits/extensions
git clone https://github.com/mstrofnone/lnbits-nostrnip5namecoin nostrnip5namecoin
```

Restart LNbits. The extension will run its migrations on first start.

## 3. Configure RPC in the admin page

In LNbits → Extensions → Nostr NIP-05 (Namecoin):

- RPC URL: `http://127.0.0.1:8336/` (default)
- RPC user / password: from `namecoin.conf`
- Wallet name: the name of the namecoind wallet that holds your names
- Auto-publish: leave off for v0.1 (manual publish is safer)
- Batch window: ignored in v0.1

Click Save.

## 4. Register your base name

In the admin page click **New Namecoin name** and fill in:

- Basename: e.g. `testls` (the extension stores this as the Namecoin
  name `d/testls` and serves the handle suffix `testls.bit`)
- Wallet: the LNbits wallet that will receive sats
- Currency: `sats` or any fiat ISO code supported by LNbits
- Cost per year: the price for one identity-year

## 5. Issue an identity

The buyer-facing flow is HTTP-API only in v0.1:

```sh
# Check availability
curl -H "X-API-Key: $INVOICE_KEY" \
  "$LNBITS/nostrnip5namecoin/api/v1/names/$NAME_ID/availability?local_part=alice&years=1"

# Stage identity + mint invoice
curl -X POST -H "X-API-Key: $INVOICE_KEY" \
  -H "Content-Type: application/json" \
  -d '{"name_id":"'$NAME_ID'","local_part":"alice","pubkey":"<64-hex>","years":1,"create_invoice":true}' \
  "$LNBITS/nostrnip5namecoin/api/v1/names/$NAME_ID/identities"
```

The buyer pays the returned `payment_request`. After payment the identity
moves to `pending_publish`.

## 6. Publish on-chain

In the admin page open the name and click **Publish pending on-chain**.
This broadcasts a single `name_update` containing all pending issuances
for that name.

```sh
# Or via API:
curl -X POST -H "X-API-Key: $ADMIN_KEY" \
  "$LNBITS/nostrnip5namecoin/api/v1/names/$NAME_ID/publish"
```

The response includes the `txid`. After ~10 minutes of confirmation,
NIP-05-Namecoin clients will resolve `alice@yourbase.bit` to the buyer's
pubkey.

## 7. Verify

Any NIP-05-Namecoin-aware client works. For a quick check using
`namecoin-cli`:

```sh
namecoin-cli name_show d/yourbase | jq '.value | fromjson | .nostr.names'
```

## Known limits

- **520-byte value cap.** If your base name already carries DNS / Tor /
  import records, the headroom for identities is small. The extension
  refuses to broadcast payloads above the cap with a clear error. v0.2
  will write overflow into an `import`-chain child name automatically.
- **Confirmations take ~10 min.** Each issuance is an on-chain tx.
- **Names expire.** Namecoin names live ~250 days (36 000 blocks). Renew
  with `name_update` (no value change required). v0.2 will alert.
