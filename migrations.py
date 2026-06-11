from lnbits.db import Database


async def m001_initial(db: Database):
    await db.execute(f"""
        CREATE TABLE nostrnip5namecoin.names (
            id TEXT PRIMARY KEY,
            wallet TEXT NOT NULL,
            basename TEXT NOT NULL UNIQUE,
            currency TEXT NOT NULL,
            cost REAL NOT NULL,
            time TIMESTAMP NOT NULL DEFAULT {db.timestamp_now}
        );
    """)

    await db.execute(f"""
        CREATE TABLE nostrnip5namecoin.identities (
            id TEXT PRIMARY KEY,
            name_id TEXT NOT NULL,
            local_part TEXT NOT NULL,
            pubkey TEXT NOT NULL,
            years INTEGER NOT NULL DEFAULT 1,
            status TEXT NOT NULL DEFAULT 'pending_payment',
            txid TEXT NOT NULL DEFAULT '',
            invoice_payment_hash TEXT NOT NULL DEFAULT '',
            invoice_amount_sats INTEGER NOT NULL DEFAULT 0,
            error_message TEXT NOT NULL DEFAULT '',
            owner_id TEXT NOT NULL DEFAULT '',
            time TIMESTAMP NOT NULL DEFAULT {db.timestamp_now},
            FOREIGN KEY(name_id) REFERENCES {db.references_schema}names(id)
        );
    """)

    await db.execute("""
        CREATE UNIQUE INDEX idx_identities_name_local_active
        ON nostrnip5namecoin.identities (name_id, local_part)
        WHERE status = 'active';
    """)

    await db.execute(f"""
        CREATE TABLE nostrnip5namecoin.settings (
            owner_id TEXT PRIMARY KEY,
            rpc_url TEXT NOT NULL DEFAULT 'http://127.0.0.1:8336/',
            rpc_user TEXT NOT NULL DEFAULT '',
            rpc_password TEXT NOT NULL DEFAULT '',
            rpc_wallet TEXT NOT NULL DEFAULT '',
            auto_publish BOOLEAN NOT NULL DEFAULT false,
            auto_publish_max_fee_sats INTEGER NOT NULL DEFAULT 0,
            publish_batch_seconds INTEGER NOT NULL DEFAULT 600,
            time TIMESTAMP NOT NULL DEFAULT {db.timestamp_now}
        );
    """)
