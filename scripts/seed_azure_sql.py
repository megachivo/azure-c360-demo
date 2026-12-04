#!/usr/bin/env python3
"""Load the dbdemos C360 orders into Azure SQL (the demo's ERP system).

  --mode initial      (re)create dbo.orders and load order files 0-8 (~160k rows)
  --mode incremental  insert order file 9, re-dated to the last few hours (the live "new orders" moment)
  --mode count        print row count

Connection details come from Terraform outputs, and the password from Azure Key Vault.
"""
import argparse
import datetime as dt
import glob
import json
import os
import random
import re
import subprocess
import sys

import pymssql

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TF = os.path.join(ROOT, "infra", "terraform")
ORDERS = os.path.join(ROOT, "_source", "dataset", "retail", "c360", "orders")
UUID = re.compile(r"^[0-9a-f-]{36}$")


def tf_output(name):
    return subprocess.check_output(["terraform", f"-chdir={TF}", "output", "-raw", name], text=True).strip()


def connect():
    kv = tf_output("key_vault_name")
    pwd = subprocess.check_output(
        ["az", "keyvault", "secret", "show", "--vault-name", kv, "--name", "sql-password", "--query", "value", "-o", "tsv"],
        text=True,
    ).strip()
    return pymssql.connect(
        server=tf_output("sql_server_fqdn"),
        user=tf_output("sql_admin_user"),
        password=pwd,
        database=tf_output("sql_database"),
        port=1433,
        tds_version="7.4",
        login_timeout=30,
    )


DDL = """
IF OBJECT_ID('dbo.orders', 'U') IS NULL
CREATE TABLE dbo.orders (
    order_pk         INT IDENTITY(1,1) PRIMARY KEY,
    id               NVARCHAR(36) NULL,  -- ~2% NULL on purpose (dbdemos data-quality story)
    user_id          NVARCHAR(36) NULL,  -- ~2% NULL on purpose
    transaction_date DATETIME2(0) NOT NULL,
    item_count       INT          NOT NULL,
    amount           INT          NOT NULL
);
"""


def read_orders(files, redate=False):
    now = dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)
    for path in files:
        with open(path) as fh:
            for line in fh:
                r = json.loads(line)
                oid, uid = r.get("id"), r.get("user_id")
                if (oid and not UUID.match(oid)) or (uid and not UUID.match(uid)):
                    continue
                ts = dt.datetime.strptime(r["transaction_date"], "%m-%d-%Y %H:%M:%S")
                if redate:
                    ts = now - dt.timedelta(minutes=random.randint(1, 240))
                yield (_q(oid), _q(uid), ts.strftime("%Y-%m-%d %H:%M:%S"), int(r["item_count"]), int(r["amount"]))


def _q(v):
    return "NULL" if v is None else "'%s'" % v


def insert(conn, rows, batch=1000):
    cur = conn.cursor()
    buf, total = [], 0
    for row in rows:
        buf.append("(%s,%s,'%s',%d,%d)" % row)  # values validated above (uuid / date / int)
        if len(buf) == batch:
            total += _flush(cur, buf)
            buf = []
    if buf:
        total += _flush(cur, buf)
    conn.commit()
    return total


def _flush(cur, buf):
    # Idempotent: skip ids that are already loaded.
    cur.execute(
        "INSERT INTO dbo.orders (id, user_id, transaction_date, item_count, amount) "
        "SELECT v.* FROM (VALUES " + ",".join(buf) + ") AS v(id, user_id, transaction_date, item_count, amount) "
        "WHERE v.id IS NULL OR NOT EXISTS (SELECT 1 FROM dbo.orders o WHERE o.id = v.id)"
    )
    return cur.rowcount


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--mode", choices=["initial", "incremental", "count"], default="initial")
    args = p.parse_args()

    files = sorted(glob.glob(os.path.join(ORDERS, "*.json")))
    if len(files) < 10 and args.mode != "count":
        sys.exit(f"Expected 10 order files in {ORDERS}; run scripts/seed_data.sh first.")

    with connect() as conn:
        cur = conn.cursor()
        if args.mode == "initial":
            cur.execute("IF OBJECT_ID('dbo.orders', 'U') IS NOT NULL DROP TABLE dbo.orders")
            cur.execute(DDL)
            conn.commit()
            n = insert(conn, read_orders(files[:9]))
            print(f"  inserted {n:,} orders into dbo.orders")
        elif args.mode == "incremental":
            n = insert(conn, read_orders(files[9:10], redate=True))
            print(f"  inserted {n:,} NEW orders (dated within the last 4 hours)")
        cur.execute("SELECT COUNT(*), MAX(transaction_date) FROM dbo.orders")
        count, latest = cur.fetchone()
        print(f"  dbo.orders now has {count:,} rows (latest transaction {latest})")


if __name__ == "__main__":
    main()
